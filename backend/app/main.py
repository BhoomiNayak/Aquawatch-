import logging
import asyncio
import os
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import time

from app.config import get_settings
from app.database import engine, Base
from app.api.reports import router as reports_router
from app.api.water_bodies import router as water_bodies_router
from app.api.alerts import router as alerts_router

settings = get_settings()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("aquawatch")

def recover_interrupted_reports():
    from app.database import SessionLocal
    from app.models import Report
    from app.api.reports import _enrich_report_with_satellite
    with SessionLocal() as db:
        pending = (db.query(Report.id, Report.water_body_id)
                   .filter(Report.satellite_status == "processing",
                           Report.created_at < datetime.now(timezone.utc) - timedelta(minutes=2))
                   .order_by(Report.created_at).limit(20).all())
    for report_id, body_id in pending:
        _enrich_report_with_satellite(report_id, body_id)


async def recovery_loop():
    while True:
        try:
            await asyncio.to_thread(recover_interrupted_reports)
        except Exception:
            logger.exception("Could not recover interrupted reports")
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app):
    await startup()
    recovery = asyncio.create_task(recovery_loop())
    try:
        yield
    finally:
        recovery.cancel()
        with suppress(asyncio.CancelledError):
            await recovery


# Create FastAPI app
app = FastAPI(
    lifespan=lifespan,
    title=settings.app_name,
    version=settings.app_version,
    description="Citizen-science water body health monitoring API",
)

# CORS middleware — allow all for demo
origins = settings.cors_origins.split(",") if settings.cors_origins != "*" else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(reports_router, prefix="/api/v1", tags=["Reports"])
app.include_router(water_bodies_router, prefix="/api/v1", tags=["Water Bodies"])
app.include_router(alerts_router, prefix="/api/v1", tags=["Alerts"])

dashboard_dir = Path(__file__).resolve().parents[2] / "dashboard"
if dashboard_dir.is_dir():
    app.mount("/dashboard", StaticFiles(directory=dashboard_dir, html=True), name="dashboard")


# Request logging middleware
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    elapsed = time.time() - start
    logger.info(f"{request.method} {request.url.path} -> {response.status_code} ({elapsed:.2f}s)")
    return response


# Global exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled error on {request.method} {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again."},
    )


def _ensure_satellite_columns():
    """Idempotently add the satellite_* columns to an existing reports table.

    Base.metadata.create_all() creates missing tables but never ALTERs existing
    ones, so a DB created before the satellite feature would lack these columns.
    Postgres supports ADD COLUMN IF NOT EXISTS, making this safe to run always.
    """
    from sqlalchemy import text
    stmts = [
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS captured_at TIMESTAMPTZ",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS inspection_outcome JSON",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS river_objects JSON",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS review_estimate JSON",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_evidence JSON",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_status VARCHAR(20) DEFAULT 'pending'",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_ndci DOUBLE PRECISION",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_exceeds_clean_baseline BOOLEAN",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_spatial_confidence VARCHAR(10)",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_corroboration VARCHAR(20)",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_mode VARCHAR(20)",
        "ALTER TABLE reports ADD COLUMN IF NOT EXISTS satellite_checked_at TIMESTAMPTZ",
    ]
    with engine.begin() as conn:
        for statement in stmts:
            conn.execute(text(statement))



async def startup():
    """Create database tables on startup and warm up ML models."""
    from app.models import (  # noqa: F401
        water_body, report, risk_score, authority, alert,
    )
    Base.metadata.create_all(bind=engine)
    _ensure_satellite_columns()
    logger.info(f"AquaWatch API v{settings.app_version} started")
    logger.info(f"Database: {settings.database_url.split('@')[-1] if '@' in settings.database_url else 'configured'}")

    # Warm up EfficientNet on startup so the first request is fast
    import threading
    def _warmup():
        try:
            import numpy as np
            import cv2
            logger.info("Warming up EfficientNet...")
            blank = np.zeros((224, 224, 3), dtype=np.uint8)
            _, img_bytes = cv2.imencode('.jpg', blank)
            from app.api.reports import _run_efficientnet
            if _run_efficientnet(img_bytes.tobytes())["available"]:
                logger.info("EfficientNet warmed up")
        except Exception as e:
            logger.warning(f"Model warmup skipped: {e}")
    sample = Path(__file__).resolve().parents[1] / "test_images" / "algae.jpg"
    if os.getenv("AQUAWATCH_DEMO_WARMUP") == "true" and sample.is_file():
        def warm_demo_models():
            from app.api.reports import _run_efficientnet, detect_objects, estimate_priority
            photo = sample.read_bytes()
            _run_efficientnet(photo)
            if settings.experimental_triage:
                estimate_priority(photo)
            detect_objects(photo)
            logger.info("Demo model warm-up finished")

        try:
            await asyncio.to_thread(warm_demo_models)
        except Exception:
            logger.exception("Demo warm-up failed")
    else:
        threading.Thread(target=_warmup, daemon=True).start()


@app.get("/api/v1/health")
def health_check():
    """Health check endpoint."""
    import cv2
    from sqlalchemy import text
    from sqlalchemy.exc import SQLAlchemyError
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(status_code=503, content={"status": "database_unavailable"})
    return {
        "status": "healthy",
        "version": settings.app_version,
        "app": settings.app_name,
        "opencv_version": cv2.__version__,
    }
