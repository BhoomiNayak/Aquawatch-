"""Exercise the trained model, abstention, cached satellite lookup and alert draft.

Run from backend with the presentation assets and a local Postgres admin account.
All writes go into a fresh disposable database.
"""
import os
import subprocess
import sys
import uuid
from io import BytesIO
from pathlib import Path

from PIL import Image
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


def run_uploads():
    from fastapi.testclient import TestClient
    from app.main import app
    from app.database import SessionLocal
    from app.models.alert import Alert

    from datetime import datetime, timezone
    from unittest.mock import patch
    from app.services import satellite
    original_lookup = satellite.get_satellite_status_for_water_body

    def check_urgent_before_lookup(db, lake, **args):
        if args.get("issue") == "fish_kill":
            with SessionLocal() as other:
                assert other.query(Alert).filter_by(status="pending_review", risk_level="high").count() >= 1
        return original_lookup(db, lake, **args)

    blank = BytesIO()
    Image.new("RGB", (200, 200), (120, 120, 120)).save(blank, "JPEG")
    cases = [(Path("test_images/algae.jpg").read_bytes(), "algal_bloom"),
             (blank.getvalue(), "fish_kill")]
    with TestClient(app) as client, patch("app.api.reports.get_satellite_status_for_water_body",
                                          side_effect=check_urgent_before_lookup):
        for photo, issue in cases:
            response = client.post("/api/v1/analyze-water",
                files={"image": ("sample.jpg", photo, "image/jpeg")},
                data={"latitude": 12.9373, "longitude": 77.6784, "contamination_type": issue})
            assert response.status_code == 201, response.text
            data = response.json()
            estimate = data["review_estimate"]
            report = client.get("/api/v1/reports/" + data["report_id"]).json()
            detected = data["analysis"]["river_objects"]
            assert detected["status"] == "assessed" and report["river_objects"] == detected
            assert all(obj["label"] in {"floating_waste","river_vegetation"} for obj in detected["objects"])
            assert report["risk_level"] == estimate["level"] and report["review_estimate"] == estimate
            assert report["satellite_verdict"]["mode"] == "cached_lake"
            assert report["satellite_verdict"]["status"] == "done"
            if issue == "fish_kill":
                assert estimate["level"] == "needs_review" and estimate["reason"] == "insufficient_image_detail"
                assert data["analysis"]["forel_ule"]["fu_index"] is None
                with SessionLocal() as db:
                    assert db.query(Alert).filter_by(report_id=data["report_id"]).one().status == "pending_review"
            else:
                assert estimate["reason"] in {"visual_estimate", "ambiguous_photo"}, estimate
            print(issue, estimate, report["satellite_verdict"]["mode"])

        with patch.object(satellite,"_recent_lake",return_value={"available":True,"live_ndci":1.0,"water_pixel_count":12}):
            response = client.post("/api/v1/analyze-water",files={"image":("sample.jpg",blank.getvalue(),"image/jpeg")},
                data={"latitude":12.9373,"longitude":77.6784,"contamination_type":"algal_bloom",
                      "captured_at":datetime.now(timezone.utc).isoformat()})
        assert response.status_code == 201,response.text
        report_id=response.json()["report_id"]
        report=client.get("/api/v1/reports/"+report_id).json()
        assert report["inspection_priority"]=="high" and report["risk_level"]=="needs_review"
        assert report["satellite_verdict"]["evidence"]["supports_algae_review"]
        with SessionLocal() as db:
            assert db.query(Alert).filter_by(report_id=report_id).one().risk_level=="high"
        path="/api/v1/reports/"+report_id+"/inspection"
        payload={"outcome":"inconclusive"}
        assert client.put(path,json=payload).status_code==403
        headers={"X-Operator-Token":os.environ["OPERATOR_TOKEN"]}
        first=client.put(path,json=payload,headers=headers)
        assert first.status_code==200 and first.json()["outcome"]=="inconclusive"
        assert client.put(path,json=payload,headers=headers).json()==first.json()
        print("Satellite promotion and authenticated inspection outcome passed.")


def main():
    from app.config import get_settings
    url = make_url(get_settings().database_url)
    name = "aquawatch_test_" + uuid.uuid4().hex
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("CREATE DATABASE " + name))
    try:
        test_url = url.set(database=name)
        engine = create_engine(test_url)
        with engine.begin() as connection:
            connection.execute(text("CREATE EXTENSION postgis"))
        engine.dispose()
        env = dict(os.environ, DATABASE_URL=test_url.render_as_string(hide_password=False),
                   OPERATOR_TOKEN=uuid.uuid4().hex, DEBUG="false", EXPERIMENTAL_TRIAGE="true", ALERTS_DRY_RUN="true", ALERTS_ENABLED="true",
                   PYTHONIOENCODING="utf-8")
        for args in [["seed.py"], ["seed_authorities.py"], [__file__, "--uploads"]]:
            subprocess.run([sys.executable, *args], env=env, check=True)
    finally:
        with admin.connect() as connection:
            connection.execute(text("DROP DATABASE " + name + " WITH (FORCE)"))
        admin.dispose()


if __name__ == "__main__":
    run_uploads() if sys.argv[1:] == ["--uploads"] else main()
