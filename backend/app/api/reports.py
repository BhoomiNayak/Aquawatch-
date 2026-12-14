"""
Report API — POST /analyze-water

Accepts a photo + metadata, runs the 7-factor CV analysis pipeline,
matches to nearest water body, stores results, returns full breakdown.
"""

import os
import uuid
from datetime import datetime, timezone, timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile, HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.services.river_detector import detect_objects
from app.services.triage import estimate_priority
from app.database import get_db, SessionLocal
from app.models.report import Report
from app.models.water_body import WaterBody
from app.models.risk_score import RiskScore
from app.services.cv_analysis import analyze_image
from app.services.risk_scoring import calculate_risk_from_analysis
from app.services.water_body_matcher import find_nearest_water_body
from app.services.satellite import get_satellite_status_for_water_body
from app.services.alerting import create_alert_candidate

import logging

log = logging.getLogger("aquawatch.reports")

router = APIRouter()


def _enrich_report_with_satellite(report_id: str, water_body_id: str):
    """Background task: run the satellite lookup and persist the verdict.

    Opens its OWN DB session — the request-scoped session from Depends(get_db)
    is already closed by the time a BackgroundTask runs. The satellite call
    (cached lake or live Earth Engine point query) can take 15-60s, which is
    exactly why this is off the request path.
    """
    db = SessionLocal()
    try:
        report = (db.query(Report)
                  .filter_by(id=report_id, satellite_status="processing")
                  .with_for_update(skip_locked=True).one_or_none())
        water_body = db.get(WaterBody, water_body_id)
        if report is None or water_body is None:
            return

        status = get_satellite_status_for_water_body(
            db, water_body, latitude=report.latitude, longitude=report.longitude,
            captured_at=report.captured_at, issue=report.contamination_type, reported_at=report.created_at)
        report.satellite_evidence = {
            key: status[key] for key in ("latest_date", "window_days", "window_start",
                "window_end_exclusive", "water_pixel_count", "buffer_m", "scenes_used", "reason",
                "review_reason", "supports_algae_review", "seasonal_p75", "seasonal_months")
            if status.get(key) is not None
        }

        report.satellite_ndci = status.get("live_ndci", status.get("ndci_latest"))
        report.satellite_exceeds_clean_baseline = status.get("exceeds_clean_baseline")
        report.satellite_spatial_confidence = status.get("spatial_confidence")
        report.satellite_corroboration = status.get("corroboration")
        report.satellite_mode = status.get("mode")
        report.satellite_status = "done" if status.get("available") else "unavailable"
        report.satellite_checked_at = datetime.now(timezone.utc)
        # Commit the verdict and its review candidate in one transaction.
        create_alert_candidate(db, report, water_body)
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log.warning(f"satellite enrichment failed for {report_id}: {exc}")
        try:
            report = db.get(Report, report_id)
            if report is not None and report.satellite_status == "processing":
                report.satellite_status = "error"
                report.satellite_checked_at = datetime.now(timezone.utc)
                water_body = db.get(WaterBody, water_body_id)
                if water_body is not None:
                    create_alert_candidate(db, report, water_body)
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def _satellite_verdict(report: Report) -> dict:
    """Serialize a report's satellite columns into a verdict payload."""
    return {
        "status": report.satellite_status,
        "evidence": report.satellite_evidence or {},
        "ndci": report.satellite_ndci,
        "exceeds_clean_baseline": report.satellite_exceeds_clean_baseline,
        "spatial_confidence": report.satellite_spatial_confidence,
        "corroboration": report.satellite_corroboration,
        "mode": report.satellite_mode,
        "checked_at": report.satellite_checked_at.isoformat()
        if report.satellite_checked_at else None,
    }

# Max image size: 10MB
MAX_IMAGE_SIZE = get_settings().max_image_size_mb * 1024 * 1024

# EfficientNet model (lazy loaded)
_eff_model = None
_eff_idx_to_class = None


def _load_efficientnet():
    """Lazy-load EfficientNet model."""
    global _eff_model, _eff_idx_to_class
    if _eff_model is not None:
        return

    model_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "models", "efficientnet_water_quality.pt"
    )

    if not os.path.exists(model_path):
        return

    import torch
    import torch.nn as nn
    from torchvision import models as tv_models

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    checkpoint = torch.load(model_path, map_location=device, weights_only=False)

    model = tv_models.efficientnet_b0(weights=None)
    model.classifier = nn.Sequential(
        nn.Dropout(p=0.3),
        nn.Linear(model.classifier[1].in_features, 2),
    )
    model.load_state_dict(checkpoint['model_state_dict'])
    model.eval()
    model = model.to(device)

    _eff_idx_to_class = {v: k for k, v in checkpoint['class_to_idx'].items()}
    _eff_model = model


def _run_efficientnet(image_bytes: bytes) -> dict:
    """Run EfficientNet on image bytes."""
    unavailable = {"available": False, "prediction": "unknown", "confidence": 0.0, "bad_probability": 0.0}
    try:
        _load_efficientnet()
        if _eff_model is None:
            return unavailable
        import io
        import torch
        from torchvision import transforms
        from PIL import Image

        device = next(_eff_model.parameters()).device
        transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        img_tensor = transform(img).unsqueeze(0).to(device)

        with torch.no_grad():
            outputs = _eff_model(img_tensor)
            probs = torch.softmax(outputs, dim=1)
            confidence, predicted = torch.max(probs, 1)

        pred_class = _eff_idx_to_class[predicted.item()]
        return {
            "available": True,
            "prediction": pred_class,
            "confidence": round(confidence.item(), 3),
            "bad_probability": round(float(probs[0][next(i for i, label in _eff_idx_to_class.items() if label == "bad")].item()), 3),
        }
    except Exception as e:
        log.warning("EfficientNet unavailable: %s", e)
        return unavailable

# Valid contamination types
VALID_CONTAMINATION_TYPES = {
    "industrial_discharge", "sewage", "algal_bloom", "solid_waste",
    "agricultural_runoff", "fish_kill", "foam", "oil_spill", "others",
}


@router.post("/analyze-water", status_code=201)
def analyze_water(
    background_tasks: BackgroundTasks,
    image: UploadFile = File(..., description="Photo of water body (JPEG/PNG, max 10MB)"),
    latitude: float = Form(..., ge=-90, le=90),
    longitude: float = Form(..., ge=-180, le=180),
    contamination_type: str = Form(...),
    reporter_name: str = Form(None, max_length=100),
    captured_at: datetime | None = Form(None),
    notes: str = Form(None, max_length=2000),
    db: Session = Depends(get_db),
):
    """
    Submit a water body photo for analysis.

    Accepts multipart/form-data with an image file and metadata fields.
    Runs 7-factor CV analysis, finds nearest water body, stores report,
    and returns the full analysis breakdown.
    """
    if captured_at is not None:
        if captured_at.tzinfo is None or captured_at > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise HTTPException(422, "Capture time must include a timezone and cannot be in the future")
        captured_at = captured_at.astimezone(timezone.utc)
    # Validate contamination type
    if contamination_type not in VALID_CONTAMINATION_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid contamination_type. Must be one of: {', '.join(sorted(VALID_CONTAMINATION_TYPES))}",
        )

    # Validate image content type
    if image.content_type not in ("image/jpeg", "image/png", "image/jpg"):
        raise HTTPException(
            status_code=400,
            detail="Image must be JPEG or PNG format.",
        )

    # Read image bytes
    image_bytes = image.file.read(MAX_IMAGE_SIZE + 1)

    # Check size
    if len(image_bytes) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"Image too large. Maximum size is {MAX_IMAGE_SIZE // (1024*1024)}MB.",
        )

    if len(image_bytes) == 0:
        raise HTTPException(
            status_code=400,
            detail="Image file is empty.",
        )

    from io import BytesIO
    from PIL import Image, UnidentifiedImageError
    try:
        with Image.open(BytesIO(image_bytes)) as header:
            if header.format not in {"PNG", "JPEG"} or header.width * header.height > 24_000_000:
                raise HTTPException(400, "Upload a JPEG or PNG of up to 24 megapixels")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Invalid or oversized image") from exc

    # Run CV analysis pipeline
    try:
        cv_results = analyze_image(image_bytes)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # EyeOnWater labels describe photo suitability for colour measurement.
    eff_result = _run_efficientnet(image_bytes)
    eff_result["task"] = "colour_photo_suitability"
    if eff_result["prediction"] == "bad" and eff_result["confidence"] >= .7:
        cv_results["forel_ule"].update(fu_index=None, fu_color_name="Unavailable",
                                       status="unsuitable_for_colour", hue_degrees=None)

    river_objects = detect_objects(image_bytes)
    risk_result = calculate_risk_from_analysis(cv_results)
    review_estimate = estimate_priority(image_bytes) if get_settings().experimental_triage else None
    risk_result["indicator_level"] = risk_result["risk_level"]
    risk_result["risk_level"] = review_estimate["level"] if review_estimate else "needs_review"
    risk_result["score_kind"] = "visual_indicator_index"

    # Find nearest water body (or create new one)
    water_body, distance_meters = find_nearest_water_body(db, latitude, longitude)

    # Create report record
    point_wkt = f"SRID=4326;POINT({longitude} {latitude})"
    report_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    report = Report(
        id=report_id,
        water_body_id=water_body.id,
        latitude=latitude,
        longitude=longitude,
        location=point_wkt,
        contamination_type=contamination_type,
        reporter_name=reporter_name,
        notes=notes,
        forel_ule_index=cv_results["forel_ule"]["fu_index"],
        forel_ule_color=cv_results["forel_ule"]["fu_color_name"],
        algae_percentage=float(cv_results["algae"]["algae_percentage"]),
        foam_detected=bool(cv_results["foam"]["foam_detected"]),
        foam_coverage_pct=float(cv_results["foam"]["foam_coverage_percentage"]),
        turbidity_score=float(cv_results["turbidity"]["turbidity_score"]),
        composite_score=float(risk_result["composite_score"]),
        risk_level=risk_result["risk_level"],
        captured_at=captured_at,
        review_estimate=review_estimate,
        river_objects=river_objects,
        satellite_status="processing",   # background task will fill the verdict
        created_at=now,
    )
    db.add(report)

    # Update water body stats
    water_body.total_reports += 1
    water_body.last_report_at = now
    water_body.current_risk_score = float(risk_result["composite_score"])
    water_body.current_risk_level = risk_result["risk_level"]
    water_body.updated_at = now

    # Store risk score snapshot
    risk_score_record = RiskScore(
        id=str(uuid.uuid4()),
        water_body_id=water_body.id,
        risk_score=float(risk_result["composite_score"]),
        risk_level=risk_result["risk_level"],
        avg_algae_pct=float(cv_results["algae"]["algae_percentage"]),
        avg_foam_coverage=float(cv_results["foam"]["foam_coverage_percentage"]),
        avg_turbidity=float(cv_results["turbidity"]["turbidity_score"]),
        report_count=water_body.total_reports,
        window_start=now,
        window_end=now,
        created_at=now,
    )
    db.add(risk_score_record)

    # Flush the report before its alert foreign key; both commit atomically.
    db.flush()
    create_alert_candidate(db, report, water_body)

    # Commit all changes
    db.commit()

    # Dispatch the satellite lookup as a background task (off the request path).
    background_tasks.add_task(_enrich_report_with_satellite, report_id, water_body.id)

    # Build response
    return {
        "report_id": report_id,
        "status": "processing_satellite",
        "satellite_status": "processing",
        "water_body": {
            "id": water_body.id,
            "name": water_body.name,
            "distance_meters": round(distance_meters, 1),
        },
        "analysis": {
            "forel_ule": cv_results["forel_ule"],
            "algae": cv_results["algae"],
            "foam": cv_results["foam"],
            "turbidity": cv_results["turbidity"],
            "oil_sheen": cv_results["oil_sheen"],
            "color_abnormality": cv_results["color_abnormality"],
            "river_objects": river_objects,
            "surface_debris": cv_results["surface_debris"],
        },
        "efficientnet": eff_result,
        "risk": risk_result,
        "review_estimate": review_estimate,
        "created_at": now.isoformat(),
    }


def _report_payload(r: Report) -> dict:
    """Serialize a Report row (including the satellite verdict) for GET responses."""
    return {
        "id": r.id,
        "water_body_id": r.water_body_id,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "contamination_type": r.contamination_type,
        "reporter_name": r.reporter_name,
        "notes": r.notes,
        "forel_ule_index": r.forel_ule_index,
        "algae_percentage": r.algae_percentage,
        "foam_detected": r.foam_detected,
        "turbidity_score": r.turbidity_score,
        "composite_score": r.composite_score,
        "risk_level": r.risk_level,
        "inspection_priority": "high" if r.contamination_type in {"fish_kill", "oil_spill", "industrial_discharge"}
            or (r.satellite_evidence or {}).get("supports_algae_review") else r.risk_level,
        "captured_at": r.captured_at.isoformat() if r.captured_at else None,
        "review_estimate": r.review_estimate,
        "river_objects": r.river_objects,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "satellite_verdict": _satellite_verdict(r),
    }


@router.get("/reports/{report_id}")
async def get_report(report_id: str, db: Session = Depends(get_db)):
    """
    Fetch a single report, including the satellite corroboration verdict.

    Right after submission `satellite_verdict.status` is "processing"; poll this
    endpoint until it becomes "done" / "unavailable" / "error".
    """
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return _report_payload(report)


@router.get("/reports")
async def list_reports(
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    """List recent reports (most recent first), each with its satellite verdict."""
    limit = max(1, min(limit, 100))
    total = db.query(Report).count()
    rows = (db.query(Report)
            .order_by(Report.created_at.desc())
            .offset(max(0, offset))
            .limit(limit)
            .all())
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "reports": [_report_payload(r) for r in rows],
    }
