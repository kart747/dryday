"""Connect mask, match, pose, gate and projection into the localization pipeline."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass

import numpy as np

from core.gate import evaluate
from core.types import (
    LocalizeResult,
    MapBundle,
    MESSAGE_DRAIN,
    MESSAGE_NO_DRAIN,
    MESSAGE_REFUSED,
    Quality,
    Timing,
)
from locate import features, match, pose, project

try:
    from locate import mask
except ImportError:
    mask = None


def localize(
    image: np.ndarray,
    map_bundle: MapBundle,
    focal_px: float | None = None,
    use_mask: bool = True,
) -> LocalizeResult:
    """Localize the user's photo against a map.

    Args:
        image: RGB uint8 photo (H, W, 3).
        map_bundle: Loaded map to search in.
        focal_px: Optional focal length (pixels) from EXIF. If None, estimated from image size.
        use_mask: If True, mask water/road/sky/people/vehicles and use only the rest.

    Returns:
        LocalizeResult with status "located" or "refused". Always has status, result_id,
        map (if known), quality (if computed), and message. Hazards and nearby_hazards
        are filled only if status is "located" and the gate passed.
    """
    result_id = f"r_{uuid.uuid4().hex[:4]}"
    mask_ms = 0.0
    match_ms = 0.0
    pose_ms = 0.0

    # Stage 1: Extract features with optional masking
    keep = None
    if use_mask and mask is not None:
        mask_start = time.perf_counter()
        try:
            keep = mask.keep_mask(image)
        except Exception:
            # Mask failure does not fail the whole pipeline; just skip masking
            keep = None
        mask_ms = (time.perf_counter() - mask_start) * 1000

    img_features_start = time.perf_counter()
    try:
        query_features = features.extract(image, mask=keep)
    except Exception:
        return LocalizeResult(
            status="refused",
            result_id=result_id,
            reason="extract_failed",
            map=map_bundle.info,
            quality=Quality(),
            message=MESSAGE_REFUSED,
            timing_ms=Timing(mask=mask_ms),
        )
    match_ms = (time.perf_counter() - img_features_start) * 1000

    # Stage 2: Match features and get 2D-3D correspondences
    match_start = time.perf_counter()
    try:
        matches = match.match_to_map(query_features, map_bundle)
    except Exception:
        return LocalizeResult(
            status="refused",
            result_id=result_id,
            reason="match_failed",
            map=map_bundle.info,
            quality=Quality(inliers=0, inlier_ratio=0, cells=0),
            message=MESSAGE_REFUSED,
            timing_ms=Timing(mask=mask_ms, match=match_ms),
        )
    match_ms += (time.perf_counter() - match_start) * 1000

    # Stage 3: Solve pose if we have matches
    if len(matches) < 4:
        return LocalizeResult(
            status="refused",
            result_id=result_id,
            reason="too_few_matches",
            map=map_bundle.info,
            quality=Quality(inliers=0, inlier_ratio=0, cells=0),
            message=MESSAGE_REFUSED,
            timing_ms=Timing(mask=timings.mask_ms, match=timings.match_ms),
        )

    pose_start = time.perf_counter()
    try:
        rotation, translation, focal_px_refined, num_inliers, uncertainty_m = pose.localize(
            matches.points_2d,
            matches.points_3d,
            image.shape[:2][::-1],  # (width, height)
            focal_px_initial=focal_px,
        )
    except Exception:
        return LocalizeResult(
            status="refused",
            result_id=result_id,
            reason="pose_failed",
            map=map_bundle.info,
            quality=Quality(inliers=len(matches), inlier_ratio=len(matches) / len(query_features)),
            message=MESSAGE_REFUSED,
            timing_ms=Timing(mask=mask_ms, match=match_ms),
        )
    pose_ms = (time.perf_counter() - pose_start) * 1000

    # Stage 4: Compute quality metrics
    # Count unique query keypoints that were inliers (matches are already one per keypoint)
    inliers = len(matches)
    total_query = len(query_features)
    inlier_ratio = inliers / max(total_query, 1)

    # Grid cells: divide image into 4x4 grid and count cells with at least one inlier
    if inliers > 0:
        grid_h, grid_w = 4, 4
        cell_h = image.shape[0] / grid_h
        cell_w = image.shape[1] / grid_w
        cell_indices = (
            (matches.points_2d[:, 1] // cell_h).astype(int) * grid_w
            + (matches.points_2d[:, 0] // cell_w).astype(int)
        )
        cells = len(np.unique(cell_indices))
    else:
        cells = 0

    from core.geometry import camera_height_from_pose

    camera_height = camera_height_from_pose(rotation, translation)

    quality = Quality(
        inliers=inliers,
        inlier_ratio=inlier_ratio,
        cells=cells,
        uncertainty_m=uncertainty_m,
        camera_height_m=camera_height,
    )

    # Stage 5: Safety gate
    gate_decision = evaluate(quality)

    timing_result = Timing(mask=mask_ms, match=match_ms, pose=pose_ms)

    if not gate_decision.passed:
        return LocalizeResult(
            status="refused",
            result_id=result_id,
            reason=gate_decision.reasons[0] if gate_decision.reasons else "unknown",
            map=map_bundle.info,
            quality=quality,
            message=MESSAGE_REFUSED,
            timing_ms=timing_result,
        )

    # Stage 6: Project hazards (gate passed)
    hazard_views = project.project_hazards(
        map_bundle.hazards,
        rotation,
        translation,
        focal_px_refined,
        image.shape[:2][::-1],  # (width, height)
        uncertainty_m,
    )

    nearby_hazards_list = project.nearby_hazards(
        map_bundle.hazards,
        rotation,
        translation,
        focal_px_refined,
        image.shape[:2][::-1],  # (width, height)
        uncertainty_m,
    )

    # Stage 7: Choose message
    if hazard_views:
        message = MESSAGE_DRAIN
    elif nearby_hazards_list:
        message = "Open drain near you, outside this photo. Don't walk through the water."
    else:
        message = MESSAGE_NO_DRAIN

    return LocalizeResult(
        status="located",
        result_id=result_id,
        map=map_bundle.info,
        hazards=hazard_views,
        nearby_hazards=nearby_hazards_list,
        quality=quality,
        message=message,
        timing_ms=timing_result,
    )
