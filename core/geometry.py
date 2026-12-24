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
        Points behind the camera (z <= 0) have NaN coordinates.
    """
    # Transform points to camera frame: P_camera = R @ P_map + t
    points_camera = points_3d @ rotation.T + translation

    # Perspective division: p_2d = focal * (P_camera.x/z, P_camera.y/z) + principal_point
    z = points_camera[:, 2]
    with np.errstate(divide='ignore', invalid='ignore'):
        x_normalized = points_camera[:, 0] / z
        y_normalized = points_camera[:, 1] / z

    cx, cy = principal_point
    points_2d = np.column_stack([
        focal_px * x_normalized + cx,
        focal_px * y_normalized + cy,
    ])

    # Points behind camera (z <= 0) become NaN
    behind_camera = z <= 0
    points_2d[behind_camera] = np.nan

    return points_2d


def estimate_focal_length(image_size: tuple[int, int]) -> float:
    """Estimate focal length from image size.

    Uses a 26 mm equivalent lens (typical phone main camera).
    Focal length is independent of phone orientation (portrait vs landscape).

    Args:
        image_size: (width, height) in pixels.

    Returns:
        Estimated focal length in pixels.
    """
    width, height = image_size
    diagonal_px = np.hypot(width, height)
    focal_px = 26 / 43.27 * diagonal_px
    return focal_px


def camera_height_from_pose(rotation: np.ndarray, translation: np.ndarray) -> float:
    """Extract camera height above the road plane (y=0).

    Uses the camera pose to compute the camera center in world coordinates,
    then extracts the y component (height above road plane at y=0).

    Args:
        rotation: (3, 3) camera rotation matrix (map -> camera frame).
        translation: (3,) translation vector (map -> camera frame).

    Returns:
        Camera height in metres above the road plane.
    """
    # Camera center in world: C = -R^T @ t
    # Height is the y-component: height = -(R^T @ t)[1] = -(R[:, 1] @ t)
    camera_center = -rotation.T @ translation
    return float(camera_center[1])
