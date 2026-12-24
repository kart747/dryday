"""Pose estimation: PnP + RANSAC, focal length search, uncertainty re-solving, camera height."""

from __future__ import annotations

import numpy as np
import pycolmap

from core.geometry import camera_height_from_pose, estimate_focal_length

RESOLVES = 50
# How far a match may be off, as a share of the photo's long side: 4 px at 1024 px, the size
# features are found at. A fixed number of pixels is too strict for a 12 MP phone photo.
MAX_ERROR = 4 / 1024


def localize(
    kp_query_px: np.ndarray,
    points_3d_m: np.ndarray,
    image_size: tuple[int, int],
    focal_px_initial: float | None = None,
) -> tuple[np.ndarray, np.ndarray, float, int, float, np.ndarray]:
    """Solve camera pose using 2D-3D correspondences via PnP + RANSAC.

    Searches 7 focal length candidates and refines each. Returns the solution with
    the most inliers. Calculates position uncertainty via 50 re-solves on random subsets.

    Args:
        kp_query_px: (N, 2) query keypoints in original photo pixels.
        points_3d_m: (N, 3) 3D points in map metres (y=0 is road, y up).
        image_size: (width, height) of the original query photo.
        focal_px_initial: Initial focal length estimate (pixels). If None, estimated from image_size.

    Returns:
        (rotation, translation, focal_px, num_inliers, uncertainty_m, inlier_indices)
        - rotation: (3, 3) camera rotation (map -> camera frame).
        - translation: (3,) camera translation (map -> camera frame).
        - focal_px: Refined focal length in pixels.
        - num_inliers: Number of unique query keypoints used (each counted once).
        - uncertainty_m: 90th percentile of camera centre spread (metres).
        - inlier_indices: Rows of the input that fit this camera. Only these are evidence.

    Raises:
        ValueError: If fewer than 4 correspondences or no solution found.
    """
    if len(kp_query_px) < 4:
        raise ValueError(f"Need at least 4 correspondences, got {len(kp_query_px)}")

    if focal_px_initial is None:
        focal_px_initial = estimate_focal_length(image_size)

    width, height = image_size
    principal_point = (width / 2.0, height / 2.0)

    # Estimate + refine options
    est_opts = pycolmap.AbsolutePoseEstimationOptions()
    est_opts.ransac.max_error = MAX_ERROR * max(image_size)
    est_opts.ransac.random_seed = 0

    ref_opts = pycolmap.AbsolutePoseRefinementOptions()
    ref_opts.refine_focal_length = True

    # Search focal lengths: 0.7 to 1.4x the initial estimate
    focal_steps = (0.7, 0.8, 0.9, 1.0, 1.12, 1.25, 1.4)
    best_result = None
    best_focal = None
    best_inlier_mask = None

    for step in focal_steps:
        focal_candidate = focal_px_initial * step
        camera = pycolmap.Camera(
            model="SIMPLE_PINHOLE",
            width=width,
            height=height,
            params=[focal_candidate, principal_point[0], principal_point[1]],
        )

        result = pycolmap.estimate_and_refine_absolute_pose(
            kp_query_px, points_3d_m, camera, est_opts, ref_opts
        )

        if result is None:
            continue

        num_inliers = result["num_inliers"]
        if best_result is None or num_inliers > best_result["num_inliers"]:
            best_result = result
            best_focal = camera.params[0]
            best_inlier_mask = result["inlier_mask"]

    if best_result is None:
        raise ValueError("No pose solution found")

    # Extract pose
    pose = best_result["cam_from_world"]
    rotation = pose.rotation.matrix()
    translation = np.array(pose.translation)

    # Count unique query keypoints (one per keypoint, not one per match)
    inlier_indices = np.flatnonzero(best_inlier_mask)
    num_inliers = len(inlier_indices)

    # Estimate uncertainty via 50 re-solves on random inlier subsets
    uncertainty_m = _estimate_uncertainty(
        kp_query_px,
        points_3d_m,
        inlier_indices,
        best_focal,
        principal_point,
        est_opts,
        ref_opts,
    )

    return rotation, translation, best_focal, num_inliers, uncertainty_m, inlier_indices


def _estimate_uncertainty(
    kp_query_px: np.ndarray,
    points_3d_m: np.ndarray,
    inlier_indices: np.ndarray,
    focal_px: float,
    principal_point: tuple[float, float],
    est_opts: pycolmap.AbsolutePoseEstimationOptions,
    ref_opts: pycolmap.AbsolutePoseRefinementOptions,
) -> float:
    """Estimate position uncertainty from 50 random re-solves.

    Returns the 90th percentile of distances from the median camera centre, or infinity
    if more than 10% of the re-solves fail.
    """
    centres = []
    rng = np.random.default_rng(42)

    width = int(2 * principal_point[0])
    height = int(2 * principal_point[1])

    for _ in range(RESOLVES):
        # Random subset of inliers (at least half)
        subset_size = len(inlier_indices) // 2
        subset_indices = rng.choice(inlier_indices, size=subset_size, replace=False)

        kp_subset = kp_query_px[subset_indices]
        points_subset = points_3d_m[subset_indices]

        camera = pycolmap.Camera(
            model="SIMPLE_PINHOLE",
            width=width,
            height=height,
            params=[focal_px, principal_point[0], principal_point[1]],
        )

        result = pycolmap.estimate_and_refine_absolute_pose(
            kp_subset, points_subset, camera, est_opts, ref_opts
        )

        if result is not None:
            pose = result["cam_from_world"]
            rotation = pose.rotation.matrix()
            translation = np.array(pose.translation)
            centre = -rotation.T @ translation
            centres.append(centre)

    # A failed re-solve is infinitely far off. If more than 10% fail, so is the 90th percentile,
    # and the gate refuses. Leaving them out would report a shaky pose as a certain one.
    if len(centres) < 0.9 * RESOLVES:
        return float("inf")

    centres = np.array(centres)
    median_centre = np.median(centres, axis=0)
    distances = np.linalg.norm(centres - median_centre, axis=1)
    uncertainty = np.percentile(distances, 90)

    return float(uncertainty)
