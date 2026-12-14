"""Smoke-test a disposable Compose installation from the repository root."""
import argparse
import os
from pathlib import Path
import subprocess
import time
import uuid

import cv2
import numpy as np
import requests


def main(with_model=False):
    project = "aquawatch-check-" + uuid.uuid4().hex[:12]
    env = dict(os.environ, AQUAWATCH_DB_PASSWORD=uuid.uuid4().hex,
               AQUAWATCH_OPERATOR_TOKEN=uuid.uuid4().hex, AQUAWATCH_PORT="18012")
    root = Path(__file__).resolve().parents[2]
    base = "http://127.0.0.1:18012/api/v1"

    def compose(*args, **kwargs):
        overlay = ["-f", "compose.model.yml"] if with_model else []
        return subprocess.run(["docker", "compose", "-p", project, "-f", "compose.deploy.yml", *overlay, *args],
                              cwd=root, env=env, check=True, **kwargs)

    def wait_for_verdict(report_id):
        for _ in range(100):
            try:
                response = requests.get(f"{base}/reports/{report_id}", timeout=3)
                if response.ok and response.json()["satellite_verdict"]["status"] == "unavailable":
                    return
            except requests.RequestException:
                pass
            time.sleep(1)
        raise RuntimeError("Satellite lookup did not finish")

    try:
        compose("up", "--build", "-d", "--wait", "--wait-timeout", "120")
        assert requests.get(base + "/health", timeout=5).json()["status"] == "healthy"
        assert requests.get(base + "/alerts", timeout=5).status_code == 403
        key = {"X-Operator-Token": env["AQUAWATCH_OPERATOR_TOKEN"]}
        assert requests.get(base + "/alerts", headers=key, timeout=5).ok

        _, image = cv2.imencode(".jpg", np.full((160, 160, 3), (55, 120, 45), np.uint8))
        response = requests.post(base + "/analyze-water", files={"image": ("sample.jpg", image.tobytes(), "image/jpeg")},
                                 data={"latitude": 12.93, "longitude": 77.67, "contamination_type": "others"}, timeout=90)
        assert response.status_code == 201, response.text
        data = response.json()
        assert not data["efficientnet"]["available"]
        assert data["risk"]["risk_level"] == "needs_review"
        if with_model:
            assert data["review_estimate"]["reason"] == "insufficient_image_detail"
            photo = root / "backend/test_images/algae.jpg"
            response = requests.post(base + "/analyze-water", files={"image": ("algae.jpg", photo.read_bytes(), "image/jpeg")},
                                     data={"latitude": 12.93, "longitude": 77.67, "contamination_type": "algal_bloom"}, timeout=90)
            assert response.status_code == 201, response.text
            assert response.json()["analysis"]["river_objects"]["status"] == "assessed"
            assert response.json()["review_estimate"]["reason"] in {"visual_estimate", "ambiguous_photo"}
            wait_for_verdict(response.json()["report_id"])
        else:
            assert data["review_estimate"] is None
        report_id = str(uuid.UUID(data["report_id"]))
        wait_for_verdict(report_id)

        before = requests.get(base + "/alerts", headers=key, timeout=5).json()["total"]
        # Only this randomly named deployment is changed.
        compose("exec", "-T", "db", "psql", "-U", "aquawatch", "-d", "aquawatch", "-c",
                f"UPDATE reports SET satellite_status='processing', created_at=now()-interval '10 minutes' WHERE id='{report_id}'")
        compose("restart", "api")
        wait_for_verdict(report_id)

        assert requests.get(base + "/alerts", headers=key, timeout=5).json()["total"] == before

        backup = compose("exec", "-T", "db", "pg_dump", "--no-owner", "-U", "aquawatch",
                         "aquawatch", capture_output=True).stdout
        compose("exec", "-T", "db", "createdb", "-U", "aquawatch", "restore_check")
        compose("exec", "-T", "db", "psql", "-q", "-v", "ON_ERROR_STOP=1", "-U", "aquawatch",
                "-d", "restore_check", input=backup, stdout=subprocess.DEVNULL)
        count = compose("exec", "-T", "db", "psql", "-At", "-U", "aquawatch", "-d", "restore_check",
                        "-c", "SELECT count(*) FROM reports", capture_output=True).stdout.strip()
        assert count == (b"2" if with_model else b"1")
        print("Upload, persistence, operator access, restart recovery and backup restore passed.")
    finally:
        compose("down", "--volumes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-model", action="store_true")
    main(parser.parse_args().with_model)
