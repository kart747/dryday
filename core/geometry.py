"""Camera projection and geometry utilities.

Projections convert 3D points (map coordinates) to 2D pixels (original photo).
Road plane is at y=0 (metres). Camera height is in metres above road.
"""

import numpy as np


def project_points(
    points_3d: np.ndarray,
    rotation: np.ndarray,
    translation: np.ndarray,
    focal_px: float,
    principal_point: tuple[float, float],
) -> np.ndarray:
    """Project 3D points to 2D image coordinates.

    Args:
        points_3d: (N, 3) array of 3D points in map coordinates (metres).
        rotation: (3, 3) camera rotation matrix (map -> camera frame).
        translation: (3,) camera translation vector (map -> camera frame).
        focal_px: focal length in pixels (same for both axes, assumed).
        principal_point: (cx, cy) principal point in pixels.

    Returns:
        (N, 2) array of 2D points in image pixels (x, y).
        May contain points outside the image if behind camera or far away.
    """
    # Transform points to camera frame: P_camera = R @ P_map + t
    points_camera = points_3d @ rotation.T + translation

    # Perspective division: p_2d = focal * (P_camera.x/z, P_camera.y/z) + principal_point
    # Only project points in front of camera (z > 0)
    z = points_camera[:, 2]
    x_normalized = points_camera[:, 0] / np.maximum(z, 1e-6)
    y_normalized = points_camera[:, 1] / np.maximum(z, 1e-6)

    cx, cy = principal_point
    points_2d = np.column_stack([
        focal_px * x_normalized + cx,
        focal_px * y_normalized + cy,
    ])

    return points_2d


def estimate_focal_length(image_size: tuple[int, int]) -> float:
    """Estimate focal length from image size.

    Uses the assumption that diagonal FOV is ~50 degrees for typical phones.
    focal_px = (diagonal_px / 2) / tan(FOV/2)

    Args:
        image_size: (width, height) in pixels.

    Returns:
        Estimated focal length in pixels.
    """
    width, height = image_size
    diagonal_px = np.sqrt(width**2 + height**2)
    # For 50 degree diagonal FOV: tan(25°) ≈ 0.466
    focal_px = (diagonal_px / 2) / 0.466
    return focal_px


def camera_height_from_pose(translation: np.ndarray) -> float:
    """Extract camera height above the road plane (y=0).

    Args:
        translation: (3,) translation vector, where y is the height.

    Returns:
        Camera height in metres above the road plane.
    """
    return float(translation[1])
