"""The simple version DryDay is compared with: warp one map photo onto the user's photo.

It matches the same features, then treats the whole street as one flat surface. Walls and road
are different planes, so the marker is expected to land in the wrong place.
"""

from __future__ import annotations

import numpy as np
import pycolmap

from core.types import (
    MESSAGE_DRAIN,
    MESSAGE_NO_DRAIN,
    MESSAGE_REFUSED,
    HazardView,
    LocalizeResult,
    MapBundle,
    Quality,
)
from eval.score import Limits
from locate import features

MAX_ERROR_PX = 0.006  # of the photo's long side, about 6 px at 1024
GRID = 4


def _cells(px: np.ndarray, size: tuple[int, int]) -> int:
    cell = np.clip((px / size * GRID).astype(int), 0, GRID - 1)
    return len(np.unique(cell, axis=0))


def _warp(h: np.ndarray, px: np.ndarray, centre: np.ndarray) -> np.ndarray | None:
    """None if a corner ends up on the far side of the horizon."""
    out = np.column_stack([px, np.ones(len(px))]) @ h.T
    side = np.sign(h[2] @ [*centre, 1])  # the matches are on this side
    if (out[:, 2] * side <= 0).any():
        return None
    return out[:, :2] / out[:, 2:]


def localize(image: np.ndarray, bundle: MapBundle) -> LocalizeResult:
    """Same answer shape as locate.pipeline.localize, from the best single map photo."""
    query = features.extract(image)
    options = pycolmap.RANSACOptions()
    options.max_error = MAX_ERROR_PX * max(query.image_size)
    options.random_seed = 0

    best = None
    for name, mapped in bundle.features.items():
        pairs = features.match(query, mapped)
        if len(pairs) < 4:
            continue
        found = pycolmap.estimate_homography_matrix(
            mapped.keypoints[pairs[:, 1]], query.keypoints[pairs[:, 0]], options
        )
        if found and (best is None or found["num_inliers"] > best[0]["num_inliers"]):
            best = found, name, pairs

    ref = bundle.info.model_dump(include={"id", "version", "captured_on"})
    if best is None:
        return LocalizeResult(
            status="refused", reason="too_few_inliers", map=ref, message=MESSAGE_REFUSED
        )
    found, name, pairs = best
    good = pairs[found["inlier_mask"]]
    quality = Quality(
        inliers=len(good),
        inlier_ratio=len(good) / len(pairs),
        cells=_cells(query.keypoints[good[:, 0]], query.image_size),
    )
    if not Limits().allow_matches(quality):
        return LocalizeResult(
            status="refused",
            reason="too_little_evidence",
            map=ref,
            quality=quality,
            message=MESSAGE_REFUSED,
        )

    map_image = next(i for i in bundle.reconstruction.images.values() if i.name == name)
    centre = bundle.features[name].keypoints[good[:, 1]].mean(0)
    views = []
    for hazard in bundle.hazards:
        in_map = [map_image.project_point(np.array(corner)) for corner in hazard.outline_m]
        if any(px is None for px in in_map):
            continue
        px = _warp(found["H"], np.array(in_map), centre)
        if px is None or not ((px >= 0) & (px <= query.image_size)).all(1).any():
            continue
        # The flat version has no danger zone, so its marker is the outline itself.
        corners = [tuple(corner) for corner in px.tolist()]
        views.append(
            HazardView(id=hazard.id, outline_px=corners, danger_zone_px=corners, direction="")
        )
    return LocalizeResult(
        status="located",
        map=ref,
        hazards=views,
        quality=quality,
        message=MESSAGE_DRAIN if views else MESSAGE_NO_DRAIN,
    )
