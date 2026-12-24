"""Find the parts of a photo that must not be used for matching: water, ground, sky, movers.

UperNet with a ConvNeXt-Tiny backbone, trained on ADE20K. Its weights are MIT. The SegFormer
weights from PLAN.md are for "research or evaluation purposes only", which rules out a public app.
The model loads on first use, so importing this file is cheap and needs no GPU.
"""

from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

MODEL = "openmmlab/upernet-convnext-tiny"
REVISION = "876ffc56b819a829448f7e81e9f8606deef6fb65"
SHORT_SIDE_PX = 512  # the size it was trained at
MAX_SIDE_PX = 1024  # keeps very wide photos inside 4 GB
MEAN, STD = (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)

# Lanes and muddy water often come out as one of the ground classes that are not road
GROUND = {"road", "sidewalk", "path", "dirt track", "runway", "earth", "sand", "land", "floor"}
REMOVED = GROUND | {
    # water
    "water", "sea", "river", "lake", "swimming pool", "fountain", "waterfall",
    # people and vehicles
    "person", "car", "bus", "truck", "van", "minibike", "bicycle", "boat", "ship", "airplane",
    "sky",
}  # fmt: skip


@lru_cache(maxsize=1)
def _model(device: str):
    from transformers import UperNetForSemanticSegmentation

    model = UperNetForSemanticSegmentation.from_pretrained(MODEL, revision=REVISION)
    return model.eval().to(device)


def _class_ids(id2label: dict[int, str], names: set[str]) -> list[int]:
    """Class numbers of `names`. Fails if one is missing, or that class would be overlooked."""
    ids = {label.strip(): i for i, label in id2label.items()}
    missing = names - ids.keys()
    if missing:
        raise ValueError(f"the model has no class called {sorted(missing)}")
    return sorted(ids[label] for label in names)


def keep_mask(image: np.ndarray) -> np.ndarray:
    """RGB uint8 photo (H, W, 3) -> bool array (H, W), True where features may be kept."""
    return ~class_mask(image, REMOVED)


def class_mask(image: np.ndarray, names: set[str]) -> np.ndarray:
    """RGB uint8 photo (H, W, 3) -> bool array (H, W), True where the model sees one of `names`."""
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ValueError(f"need an RGB uint8 image (H, W, 3), got {image.dtype} {image.shape}")

    import torch
    from torch.nn.functional import interpolate

    device = os.environ.get("DRYDAY_DEVICE", "cuda")
    model = _model(device)
    height, width = image.shape[:2]
    scale = min(SHORT_SIDE_PX / min(height, width), MAX_SIDE_PX / max(height, width))
    size = (max(1, round(height * scale)), max(1, round(width * scale)))

    with torch.inference_mode():
        pixels = torch.from_numpy(np.array(image)).to(device).permute(2, 0, 1)[None].float() / 255
        pixels = interpolate(pixels, size, mode="bilinear", antialias=True)
        mean, std = (torch.tensor(v, device=device).view(1, 3, 1, 1) for v in (MEAN, STD))
        labels = model(pixel_values=(pixels - mean) / std).logits.argmax(1, keepdim=True)
        wanted = torch.tensor(_class_ids(model.config.id2label, names), device=device)
        found = torch.isin(labels, wanted).float()
        return (interpolate(found, (height, width), mode="nearest")[0, 0] > 0.5).cpu().numpy()
