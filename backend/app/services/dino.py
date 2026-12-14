"""Local, frozen self-supervised image encoder for the optional review model."""
from functools import lru_cache
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parents[2] / "models/dino-vits16"


@lru_cache(maxsize=1)
def encoder_and_processor():
    import torch
    from transformers import ViTConfig, ViTImageProcessor, ViTModel
    encoder = ViTModel(ViTConfig.from_pretrained(DIRECTORY), add_pooling_layer=False)
    state = torch.load(DIRECTORY / "pytorch_model.bin", map_location="cpu", weights_only=True)
    encoder.load_state_dict(state)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return encoder.to(device).eval(), ViTImageProcessor.from_pretrained(DIRECTORY), device


def encode(images):
    import torch
    encoder, processor, device = encoder_and_processor()
    with torch.inference_mode():
        inputs = processor(images, return_tensors="pt").to(device)
        vectors = encoder(**inputs).last_hidden_state[:, 0]
        return torch.nn.functional.normalize(vectors).cpu().numpy()
