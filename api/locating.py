"""Run the locating pipeline, one photo at a time."""

from __future__ import annotations

import threading

import numpy as np

from core.types import LocalizeResult, MapBundle
from locate import features, mask, pipeline

# FastAPI runs requests in parallel threads. Two photos at once would not fit a 4 GB GPU, and
# two first requests would load every model twice.
_one_at_a_time = threading.Lock()


def load_models() -> None:
    """Load all models by using each once, so the first person does not wait for it."""
    # Noise, because a plain picture has no keypoints and the matcher would never load.
    noise = np.random.default_rng(0).integers(0, 256, (480, 640, 3), np.uint8)
    with _one_at_a_time:
        mask.keep_mask(noise)
        found = features.extract(noise)
        features.match(found, found)


def locate(image: np.ndarray, bundle: MapBundle, focal_px: float | None) -> LocalizeResult:
    with _one_at_a_time:
        return pipeline.localize(image, bundle, focal_px=focal_px)
