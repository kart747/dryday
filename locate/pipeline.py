"""Connect mask, match, pose, gate and projection: one photo in, one `LocalizeResult` out."""

from __future__ import annotations

import time
import uuid

import numpy as np

from core import gate
from core.geometry import camera_height_from_pose
from core.types import (
    MESSAGE_DRAIN,
    MESSAGE_NEARBY,
    MESSAGE_NO_DRAIN,
    MESSAGE_REFUSED,
    LocalizeResult,
    MapBundle,
    Quality,
    Timing,
)
from locate import features, mask, match, pose, project

GRID = 4  # the gate counts cells of a 4 x 4 grid over the photo


def _count_cells(points_2d: np.ndarray, image_size: tuple[int, int]) -> int:
    # A keypoint can sit exactly on the right or bottom edge, so keep it in the last cell.
    cells = np.minimum((points_2d / image_size * GRID).astype(int), GRID - 1)
    return len(np.unique(cells, axis=0))


def localize(
    image: np.ndarray,
    map_bundle: MapBundle,
    focal_px: float | None = None,
    use_mask: bool = True,
) -> LocalizeResult:
    """Find where an RGB uint8 photo (H, W, 3) was taken and mark the drains in it.

    focal_px is in the photo's own pixels. None means unknown, then it is estimated.
    use_mask=False skips the mask and nothing else, for the comparison in eval/.

    A photo that can't be located is a "refused" result. Anything broken, such as a missing
    model, raises: going on without the mask would count mirrored buildings as evidence.
    """
    height, width = image.shape[:2]
    size = (width, height)
    started = time.perf_counter()
    keep = mask.keep_mask(image) if use_mask else None
    masked = time.perf_counter()
    found = match.match_to_map(features.extract(image, mask=keep), map_bundle)
    matched = time.perf_counter()

    # Only matches that fit the solved camera are evidence. The rest must not reach the gate.
    quality = Quality(inliers=0, inlier_ratio=0, cells=0)
    try:
        rotation, translation, focal, count, uncertainty, inliers = pose.localize(
            found.points_2d, found.points_3d, size, focal_px
        )
    except ValueError:  # too few matches, or no camera fits them
        pass
    else:
        quality = Quality(
            inliers=count,
            inlier_ratio=count / len(found),
            cells=_count_cells(found.points_2d[inliers], size),
            uncertainty_m=uncertainty,
            camera_height_m=camera_height_from_pose(rotation, translation),
        )
    decision = gate.evaluate(quality)
    solved = time.perf_counter()

    common = {
        "result_id": f"r_{uuid.uuid4().hex[:8]}",
        "map": map_bundle.info,
        "quality": quality,
        "timing_ms": Timing(
            mask=(masked - started) * 1000,
            match=(matched - masked) * 1000,
            pose=(solved - matched) * 1000,
        ),
    }
    if not decision.passed:
        return LocalizeResult(
            status="refused", reason=decision.reasons[0], message=MESSAGE_REFUSED, **common
        )

    where = (map_bundle.hazards, rotation, translation, focal, size, uncertainty)
    drains, nearby = project.project_hazards(*where), project.nearby_hazards(*where)
    message = MESSAGE_DRAIN if drains else MESSAGE_NEARBY if nearby else MESSAGE_NO_DRAIN
    return LocalizeResult(
        status="located", hazards=drains, nearby_hazards=nearby, message=message, **common
    )
