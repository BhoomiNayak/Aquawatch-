"""Compare the historical score, visual indicators and a candidate on unseen lakes.

Run from backend with the benchmark photos, the runtime checkpoint and sklearn.
The experimental linear model is fitted only inside each training fold.
"""
import argparse
import json
import csv
import imagehash
from PIL import Image
import sys
from pathlib import Path

import cv2
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from app.api.reports import _run_efficientnet
from app.services.cv_analysis import analyze_image, preprocess_image
from app.services.risk_scoring import calculate_risk_from_analysis, classify_risk_level



def historical_colour_score(image):
    """Reconstruct the retired RGB feature solely to reproduce the baseline."""
    palette = np.array([(29, 98, 152), (34, 114, 148), (40, 130, 140), (47, 145, 130), (55, 158, 118), (65, 168, 105), (78, 175, 90), (95, 180, 75), (115, 183, 60), (138, 185, 48), (162, 185, 38), (185, 182, 30), (205, 175, 28), (222, 165, 28), (235, 152, 30), (244, 138, 32), (248, 120, 35), (250, 100, 38), (248, 78, 40), (242, 55, 42), (232, 32, 45)], dtype=np.float32)
    rgb = cv2.cvtColor(preprocess_image(image), cv2.COLOR_BGR2RGB)
    pixels = rgb.reshape(-1, 3).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _, labels, centres = cv2.kmeans(pixels, 3, None, criteria, 5, cv2.KMEANS_RANDOM_CENTERS)
    colour = centres[np.bincount(labels.ravel()).argmax()].astype(int)
    index = np.sum((palette - colour) ** 2, axis=1).argmin()
    return float(100 - 5 * index)


def evaluate(export=None):
    directory = BASE / "datasets/local_benchmark"
    labels, groups, features, visual, previous = [], [], [], [], []
    with (directory / "indian_validation_set.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
        hashes = []
        for row in rows:
            with Image.open(directory / "images" / row["image_id"]) as image:
                hashes.append(int(str(imagehash.phash(image)), 16))
        for i, row in enumerate(rows):
            if any(j != i and (hashes[i] ^ other).bit_count() <= 6 for j, other in enumerate(hashes)):
                continue
            image = (directory / "images" / row["image_id"]).read_bytes()
            cv2.setRNGSeed(42)
            analysis = analyze_image(image)
            analysis['forel_ule']['fu_quality_score'] = historical_colour_score(image)
            risk = calculate_risk_from_analysis(analysis)
            model = _run_efficientnet(image)
            if not model["available"]:
                raise RuntimeError("The previous runtime checkpoint is required for comparison")
            score = risk["composite_score"]
            visual.append(risk["risk_level"])
            if model["prediction"] == "bad" and model["confidence"] > .70:
                score = round(min(100, score + 25 * model["bad_probability"]), 1)
            foam = analysis["foam"]["foam_coverage_percentage"]
            debris = analysis["surface_debris"]["contour_density"]
            algae = analysis["algae"]["algae_percentage"]
            if score < 36 and (foam > 30 or debris > 30 or algae > 50):
                score = min(100, 36 + .15 * foam + .1 * debris)
            previous.append(classify_risk_level(score))
            labels.append(int(row["consensus_label"]))
            groups.append(row["water_body_name"].strip().casefold())
            feature_names = sorted(risk["breakdown"])
            features.append([risk["breakdown"][key] for key in feature_names])
    names = ["low", "moderate", "high"]
    y, x = np.array(labels), np.array(features)
    candidate = np.empty_like(y)
    for train, test in StratifiedGroupKFold(5, shuffle=True, random_state=42).split(x, y, groups):
        estimator = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=1000))
        estimator.fit(x[train], y[train])
        candidate[test] = estimator.predict(x[test])
    print(f"{len(rows) - len(y)} duplicate/near-duplicate rows excluded")
    print(f"{len(y)} photos, {len(set(groups))} water-body groups")
    for name, preds in [("Previous runtime", [names.index(v) for v in previous]),
                        ("Visual score", [names.index(v) for v in visual]),
                        ("Grouped linear candidate", candidate)]:
        print(name, "accuracy", round(accuracy_score(y, preds), 3),
              "balanced accuracy", round(balanced_accuracy_score(y, preds), 3))
        print(confusion_matrix(y, preds, labels=[0, 1, 2]))

    if export:
        estimator.fit(x, y)
        scaler, model = estimator.steps[0][1], estimator.steps[1][1]
        weights = model.coef_ / scaler.scale_
        offsets = model.intercept_ - weights @ scaler.mean_
        assert np.array_equal(estimator.predict(x), np.argmax(x @ weights.T + offsets, axis=1))
        export.write_text(json.dumps(dict(version="lake-cv-1", features=feature_names,
            classes=names, weights=weights.tolist(), intercepts=offsets.tolist()), indent=2) + "\n")


if __name__ == "__main__":
    cv2.setRNGSeed(42)
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path)
    evaluate(parser.parse_args().export)
