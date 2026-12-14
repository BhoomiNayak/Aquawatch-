"""Photo-based review triage. A narrow margin routes the report to a reviewer."""
import logging
from functools import lru_cache
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageStat

MODEL_PATH = Path(__file__).resolve().parents[2] / "models/dinov2-small/review.pt"
LEVELS = ("low", "moderate", "high")


@lru_cache(maxsize=1)
def _model():
    import torch
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return torch.jit.load(str(MODEL_PATH), map_location=device).eval(), device


def estimate_priority(image_bytes):
    result = {"model": "dinov2-lake-1", "level": "needs_review", "reason": "model_unavailable"}
    if not MODEL_PATH.is_file():
        return result
    try:
        import torch
        from torchvision import transforms
        prep = transforms.Compose([transforms.Resize((224, 224)), transforms.ToTensor(),
                                   transforms.Normalize([.485, .456, .406], [.229, .224, .225])])
        with Image.open(BytesIO(image_bytes)) as image:
            rgb = image.convert("RGB")
            if max(ImageStat.Stat(rgb.resize((64, 64))).stddev) < 1:
                return {**result, "reason": "insufficient_image_detail"}
            model, device = _model()
            batch = prep(rgb).unsqueeze(0).to(device)
        with torch.inference_mode():
            probs, indices = model(batch).softmax(1)[0].topk(2)
        if (probs[0] - probs[1]).item() < .15:
            return {**result, "reason": "ambiguous_photo"}
        return {**result, "level": LEVELS[indices[0].item()], "reason": "visual_estimate"}
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        logging.getLogger(__name__).warning("Review model unavailable: %s", exc)
        return result
