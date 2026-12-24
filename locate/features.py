"""ALIKED features and LightGlue matching. Used by both mapping/ and locate/.

Models load on first use, so importing this file is cheap and needs no GPU.
"""

from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

from core.types import Features

MAX_KEYPOINTS = 2048
MAX_SIDE_PX = 1024  # 1600 px does not fit a 4 GB GPU


def _device() -> str:
    return os.environ.get("DRYDAY_DEVICE", "cuda")


@lru_cache(maxsize=1)
def _extractor(device: str):
    from lightglue import ALIKED

    # origin="corner" gives COLMAP pixel coordinates. The default is half a pixel off.
    return ALIKED(max_num_keypoints=MAX_KEYPOINTS, origin="corner").eval().to(device)


@lru_cache(maxsize=1)
def _matcher(device: str):
    from lightglue import LightGlue

    return LightGlue(features="aliked").eval().to(device)


def extract(image: np.ndarray, mask: np.ndarray | None = None) -> Features:
    """Find features in an RGB uint8 photo of shape (H, W, 3).

    mask is an optional (H, W) array, True where features may be kept.
    Keypoints come back in original photo pixels, see `core.types.Features`.
    """
    if image.ndim != 3 or image.shape[2] != 3 or image.dtype != np.uint8:
        raise ValueError(f"need an RGB uint8 image (H, W, 3), got {image.dtype} {image.shape}")
    height, width = image.shape[:2]
    if mask is not None and mask.shape != (height, width):
        raise ValueError(f"mask shape {mask.shape} does not match image {(height, width)}")

    import torch

    device = _device()
    tensor = torch.from_numpy(np.array(image)).permute(2, 0, 1)  # copy: PIL arrays are read-only
    with torch.inference_mode():
        out = _extractor(device).extract(tensor.to(device).float() / 255, resize=MAX_SIDE_PX)
    keypoints = out["keypoints"][0].cpu().numpy().astype(np.float32)
    descriptors = out["descriptors"][0].cpu().numpy().astype(np.float32)

    if mask is not None:
        # Filter afterwards: blacking out pixels first would create false edges.
        x = np.clip(np.floor(keypoints[:, 0]).astype(int), 0, width - 1)
        y = np.clip(np.floor(keypoints[:, 1]).astype(int), 0, height - 1)
        keep = mask.astype(bool)[y, x]
        keypoints, descriptors = keypoints[keep], descriptors[keep]
    return Features(keypoints, descriptors, (width, height))


def match(a: Features, b: Features) -> np.ndarray:
    """Match two photos. Row (i, j) means a.keypoints[i] matches b.keypoints[j]."""
    if len(a) == 0 or len(b) == 0:
        return np.empty((0, 2), dtype=np.int64)

    import torch

    device = _device()

    def batch(f: Features) -> dict:
        return {
            "keypoints": torch.from_numpy(f.keypoints)[None].to(device),
            "descriptors": torch.from_numpy(f.descriptors)[None].to(device),
            "image_size": torch.tensor([f.image_size], dtype=torch.float32, device=device),
        }

    with torch.inference_mode():
        out = _matcher(device)({"image0": batch(a), "image1": batch(b)})
    return out["matches"][0].cpu().numpy().astype(np.int64).reshape(-1, 2)
