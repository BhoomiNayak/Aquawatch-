"""Optional two-class detector for citizen photos. Normalized boxes use original image coordinates."""
from functools import lru_cache
import json
import logging
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parents[2] / "models/river_debris/detector.torchscript"
SIZE = 416
MIN_SCORE = .50


@lru_cache(maxsize=1)
def load_detector():
    import torch
    metadata = {"config.txt": ""}
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = torch.jit.load(str(MODEL), map_location=device, _extra_files=metadata).eval()
    config = json.loads(metadata["config.txt"])
    names = config["names"]
    labels = [names[str(i)] for i in range(2)] if isinstance(names, dict) else names
    if set(labels) != {"floating_waste", "river_vegetation"} or config["imgsz"] != [SIZE, SIZE]:
        raise ValueError("Unexpected detector metadata")
    thresholds = config.get("operating_thresholds", {label: MIN_SCORE for label in labels})
    if set(thresholds) != set(labels) or not all(0 < v <= 1 for v in thresholds.values()):
        raise ValueError("Invalid detector thresholds")
    return model, labels, device, thresholds


def detect_objects(image_bytes, *, evaluation_floor=None):
    result = {"status": "unavailable", "objects": [], "model": "river-yolo26n-v2"}
    if not MODEL.is_file():
        return result
    try:
        import torch
        model, labels, device, thresholds = load_detector()
        floor = min(thresholds.values()) if evaluation_floor is None else evaluation_floor
        image = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            return result
        h, w = image.shape[:2]
        ratio = SIZE / max(h, w)
        width, height = max(1, round(w * ratio)), max(1, round(h * ratio))
        xpad, ypad = (SIZE-width)//2, (SIZE-height)//2
        pixels = np.full((SIZE, SIZE, 3), 114, np.uint8)
        pixels[ypad:ypad+height, xpad:xpad+width] = cv2.resize(image,(width,height))[:, :, ::-1]
        tensor = torch.from_numpy(pixels).permute(2,0,1).unsqueeze(0).to(device).float().div_(255)
        with torch.inference_mode():
            rows = model(tensor)[0]
            rows = rows[rows[:,4] >= floor].cpu().tolist()
        for x1,y1,x2,y2,score,category in rows:
            if evaluation_floor is None and score < thresholds[labels[int(category)]]:
                continue
            box = np.clip([(x1-xpad)/width,(y1-ypad)/height,(x2-xpad)/width,(y2-ypad)/height],0,1)
            if box[2]>box[0] and box[3]>box[1]:
                result["objects"].append({"label": labels[int(category)], "score": round(score,3),
                                          "box_xyxy": box.round(5).tolist()})
        result["status"] = "assessed"
    except (ImportError, RuntimeError, OSError, ValueError, KeyError, cv2.error) as exc:
        logging.getLogger(__name__).warning("River detector unavailable: %s", exc)
    return result
