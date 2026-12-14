"""Fit a frozen DINOv2 review head with nested, lake-grouped validation.

From backend, use an environment with torch, transformers 4.46, sklearn,
ImageHash and Pillow. Supply local facebook/dinov2-small safetensors.
"""
import argparse
import csv
from pathlib import Path

import imagehash
import numpy as np
from PIL import Image
import torch
from torch import nn
from torch.nn import functional as F
from torchvision import transforms
from transformers import Dinov2Model
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix
from sklearn.model_selection import GridSearchCV, StratifiedGroupKFold

BASE = Path(__file__).resolve().parents[1]
WEIGHTS = BASE / "models/dinov2-small"


class Encoder(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, pixels):
        tokens = self.model(pixels, return_dict=False)[0]
        cls = F.normalize(tokens[:, 0], dim=1)
        patches = F.normalize(tokens[:, 1:].mean(dim=1), dim=1)
        return torch.cat((cls, patches), dim=1)


def fit_head(features, labels, groups):
    inner = StratifiedGroupKFold(4, shuffle=True, random_state=17)
    search = GridSearchCV(LogisticRegression(class_weight="balanced", max_iter=1000),
                          {"C": [0.1, 1, 10, 100]}, cv=inner, scoring="balanced_accuracy")
    return search.fit(features, labels, groups=groups).best_estimator_


def train(export):
    root = BASE / "datasets/local_benchmark"
    with (root / "indian_validation_set.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    hashes = []
    for row in rows:
        with Image.open(root / "images" / row["image_id"]) as image:
            hashes.append(int(str(imagehash.phash(image)), 16))
    rows = [row for i, row in enumerate(rows)
            if all(i == j or (hashes[i] ^ h).bit_count() > 6 for j, h in enumerate(hashes))]
    y = np.array([int(row["consensus_label"]) for row in rows])
    groups = np.array([row["water_body_name"].strip().casefold() for row in rows])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    encoder = Encoder(Dinov2Model.from_pretrained(WEIGHTS, local_files_only=True,
                                                   attn_implementation="eager")).eval().to(device)
    prep = transforms.Compose([transforms.Resize((224, 224)), transforms.ToTensor(),
                               transforms.Normalize([.485, .456, .406], [.229, .224, .225])])
    features = []
    with torch.inference_mode():
        for start in range(0, len(rows), 8):
            batch = []
            for row in rows[start:start+8]:
                with Image.open(root / "images" / row["image_id"]) as image:
                    batch.append(prep(image.convert("RGB")))
            features.extend(encoder(torch.stack(batch).to(device)).cpu().numpy())
    x = np.array(features)
    predictions = np.empty_like(y)
    probabilities = np.empty((len(y), 3))
    outer = StratifiedGroupKFold(5, shuffle=True, random_state=42)
    for train_idx, test_idx in outer.split(x, y, groups):
        head = fit_head(x[train_idx], y[train_idx], groups[train_idx])
        predictions[test_idx] = head.predict(x[test_idx])
        probabilities[test_idx] = head.predict_proba(x[test_idx])
    print("Accuracy", accuracy_score(y, predictions), "balanced", balanced_accuracy_score(y, predictions))
    print(confusion_matrix(y, predictions))
    top = np.sort(probabilities, axis=1)
    clear = top[:, -1] - top[:, -2] >= .15
    print("Margin >= 0.15:", clear.sum(), "of", len(y), "correct", (predictions[clear]==y[clear]).sum())
    for label, name in enumerate(("low", "moderate", "high")):
        relevant = y == label
        print(name, "assigned", (clear & relevant).sum(), "correctly assigned",
              (clear & relevant & (predictions == y)).sum(), "deferred", (~clear & relevant).sum())
    if export:
        head = fit_head(x,y,groups)
        linear = nn.Linear(x.shape[1], 3)
        with torch.no_grad():
            linear.weight.copy_(torch.from_numpy(head.coef_))
            linear.bias.copy_(torch.from_numpy(head.intercept_))
        model = nn.Sequential(encoder.cpu(), linear).eval()
        sample = torch.stack(batch[:2])
        with torch.inference_mode():
            traced = torch.jit.trace(model, sample[:1])
            assert torch.allclose(traced(sample), model(sample), atol=1e-4)
            temp = export.with_suffix(".part")
            traced.save(str(temp))
            temp.replace(export)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--export", type=Path)
    train(parser.parse_args().export)
