"""Evaluate a frozen self-supervised encoder across held-out water bodies."""
import argparse
import csv
import json
import sys
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image
from sklearn.cluster import KMeans
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import StratifiedGroupKFold

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from app.services.dino import encode, DIRECTORY


def embeddings(paths):
    vectors = []
    for start in range(0, len(paths), 8):
        images = []
        for path in paths[start:start + 8]:
            with Image.open(path) as image:
                images.append(image.convert("RGB"))
        vectors.extend(encode(images))
    return np.array(vectors)


def evaluate(export=False):
    root = BASE / "datasets/local_benchmark"
    with (root / "indian_validation_set.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    hashes = []
    for row in rows:
        with Image.open(root / "images" / row["image_id"]) as image:
            hashes.append(int(str(imagehash.phash(image)), 16))
    rows = [row for i, row in enumerate(rows)
            if all(i == j or (hashes[i] ^ other).bit_count() > 6 for j, other in enumerate(hashes))]
    x = embeddings([root / "images" / row["image_id"] for row in rows])
    labels = np.array([int(row["consensus_label"]) for row in rows])
    groups = [row["water_body_name"].strip().casefold() for row in rows]
    predictions = np.empty_like(labels)
    for train, test in StratifiedGroupKFold(5, shuffle=True, random_state=42).split(x, labels, groups):
        classifier = LogisticRegression(C=1, class_weight="balanced", max_iter=1000)
        classifier.fit(x[train], labels[train])
        predictions[test] = classifier.predict(x[test])
    print(len(labels), "photos", len(set(groups)), "water bodies")
    print("Accuracy:", accuracy_score(labels, predictions))
    print("Balanced accuracy:", balanced_accuracy_score(labels, predictions))
    print(confusion_matrix(labels, predictions, labels=[0, 1, 2]))
    if export:
        classifier.fit(x, labels)
        head = {"version": "dino-lake-1", "classes": ["low", "moderate", "high"],
                "weights": classifier.coef_.tolist(), "intercepts": classifier.intercept_.tolist(),
                "validation_accuracy": float(accuracy_score(labels, predictions))}
        path = DIRECTORY / "priority.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(head))
        temporary.replace(path)


def review_queue(directory, output, budget):
    paths = sorted(p for p in directory.rglob("*") if p.suffix.lower() in {".png", ".jpg", ".jpeg"})
    if not paths or budget < 1:
        raise ValueError("Provide at least one photo and a positive review budget")
    x = embeddings(paths)
    clustering = KMeans(n_clusters=min(len(x), budget), random_state=42, n_init=10).fit(x)
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["photo", "cluster", "photos_in_cluster", "reviewer_label"])
        for cluster in np.unique(clustering.labels_):
            members = np.flatnonzero(clustering.labels_ == cluster)
            distances = np.linalg.norm(x[members] - clustering.cluster_centers_[cluster], axis=1)
            index = members[np.argmin(distances)]
            writer.writerow([paths[index].relative_to(directory), cluster, len(members), ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", action="store_true")
    parser.add_argument("--queue-from", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--budget", type=int, default=24)
    args = parser.parse_args()
    if args.queue_from:
        if not args.output:
            parser.error("--queue-from requires --output")
        review_queue(args.queue_from, args.output, args.budget)
    else:
        evaluate(args.export)
