"""Tests for core.geometry: projection math and coordinate transforms."""

import numpy as np
import pytest

from core.geometry import (
    camera_height_from_pose,
    estimate_focal_length,
    project_points,
)


class TestProjectPoints:
    """Project 3D map points to 2D image pixels."""

    def test_identity_pose_projects_to_principal_point(self):
        """Point at camera center (after transform) projects to principal point."""
        # Point at map origin
        points_3d = np.array([[0, 0, 0]])
        # Identity rotation, translation puts origin at (0, 0, 1) in camera frame
        rotation = np.eye(3)
        translation = np.array([0, 0, 1])
        focal_px = 1000
        principal_point = (640, 360)

        points_2d = project_points(
            points_3d, rotation, translation, focal_px, principal_point
        )

        # Point should project to principal point
        assert np.allclose(points_2d, [[640, 360]], atol=1e-6)

    def test_projection_scales_with_focal_length(self):
        """Doubling focal length doubles pixel displacement from principal point."""
        points_3d = np.array([[1, 0, 1]])  # 1 meter to the right at 1 meter depth
        rotation = np.eye(3)
        translation = np.array([0, 0, 1])  # Camera 1m in front
        principal_point = (500, 500)

        # With focal 1000 pixels
        points_2d_1 = project_points(
            points_3d, rotation, translation, focal_px=1000, principal_point=principal_point
        )
        # With focal 2000 pixels
        points_2d_2 = project_points(
            points_3d, rotation, translation, focal_px=2000, principal_point=principal_point
        )

        # Displacement should double
        disp_1 = points_2d_1[0, 0] - principal_point[0]
        disp_2 = points_2d_2[0, 0] - principal_point[0]
        assert np.isclose(disp_2, 2 * disp_1)

    def test_projection_with_camera_rotation(self):
        """Points are correctly transformed by camera rotation."""
        # Point to the right in map frame
        points_3d = np.array([[1, 0, 0]])
        # Rotate 90 degrees around y-axis: right becomes away from camera
        rotation = np.array([
            [0, 0, 1],
            [0, 1, 0],
            [-1, 0, 0],
        ])
        translation = np.array([0, 0, 2])  # Camera 2m away
        focal_px = 1000
        principal_point = (640, 360)

        points_2d = project_points(
            points_3d, rotation, translation, focal_px, principal_point
        )

        # Point should project to principal point (depth=1 in camera, x=0)
        assert np.allclose(points_2d, [[640, 360]], atol=1e-3)

    def test_multiple_points(self):
        """Projects multiple points correctly."""
        points_3d = np.array([
            [0, 0, 1],
            [1, 0, 1],
            [0, 1, 1],
        ])
        rotation = np.eye(3)
        translation = np.array([0, 0, 0])
        focal_px = 1000
        principal_point = (640, 360)

        points_2d = project_points(
            points_3d, rotation, translation, focal_px, principal_point
        )

        assert points_2d.shape == (3, 2)
        # First point at origin
        assert np.allclose(points_2d[0], [640, 360])
        # Second point 1000 pixels to the right
        assert np.allclose(points_2d[1], [1640, 360])
        # Third point 1000 pixels down
        assert np.allclose(points_2d[2], [640, 1360])

    def test_handles_zero_depth_gracefully(self):
        """Points behind camera (z <= 0) become NaN."""
        points_3d = np.array([[0, 0, -1], [0, 0, 0], [1, 0, 1]])
        rotation = np.eye(3)
        translation = np.array([0, 0, 0])
        focal_px = 1000
        principal_point = (640, 360)

        points_2d = project_points(
            points_3d, rotation, translation, focal_px, principal_point
        )
        assert points_2d.shape == (3, 2)
        # Points behind camera should be NaN
        assert np.all(np.isnan(points_2d[0]))  # z = -1
        assert np.all(np.isnan(points_2d[1]))  # z = 0
        # Point in front should be valid
        assert np.isfinite(points_2d[2, 0]) and np.isfinite(points_2d[2, 1])


class TestEstimateFocalLength:
    """Estimate focal length from image dimensions."""

    def test_estimate_is_reasonable(self):
        """Estimated focal length is in a reasonable range."""
        # Phone-like resolution
        focal = estimate_focal_length((1920, 1080))
        # For 1920x1080, diagonal is ~2203 px
        # Reasonable focal lengths are 400-3000 px for phones
        assert 400 < focal < 3000

    def test_larger_image_has_larger_focal(self):
        """Larger image size yields larger focal length estimate."""
        focal_small = estimate_focal_length((640, 480))
        focal_large = estimate_focal_length((1920, 1440))
        assert focal_large > focal_small


class TestCameraHeightFromPose:
    """Extract camera height from camera pose (rotation + translation)."""

    def test_height_from_upright_camera(self):
        """Camera height when camera is upright (identity rotation)."""
        # Camera at world position (0, 1.5, 3), looking straight ahead
        # In camera-to-world: P_camera = R @ P_world + t
        # At camera center: 0 = R @ C_world + t => t = -R @ C_world
        # For identity R: t = -C_world = (0, -1.5, -3)
        rotation = np.eye(3)
        translation = np.array([0.0, -1.5, -3.0])
        height = camera_height_from_pose(rotation, translation)
        assert np.isclose(height, 1.5)

    def test_height_from_tilted_camera(self):
        """Camera height with rotation (tilted camera)."""
        # Camera at world position (0, 1.5, 3), rotated 30 degrees around x-axis
        angle = np.radians(30)
        rotation = np.array([
            [1, 0, 0],
            [0, np.cos(angle), -np.sin(angle)],
            [0, np.sin(angle), np.cos(angle)],
        ])
        # t = -R @ C_world where C_world = (0, 1.5, 3)
        c_world = np.array([0.0, 1.5, 3.0])
        translation = -rotation @ c_world
        height = camera_height_from_pose(rotation, translation)
        assert np.isclose(height, 1.5)

    def test_negative_height(self):
        """Handles negative heights (camera below road)."""
        rotation = np.eye(3)
        # Camera at (0, -0.5, 0)
        translation = np.array([0.0, 0.5, 0.0])
        height = camera_height_from_pose(rotation, translation)
        assert np.isclose(height, -0.5)


class TestProjectionRoundTrip:
    """Integration tests: project points, verify consistency."""

    def test_multiple_points_at_different_depths(self):
        """Points at different depths project consistently."""
        # Points at z=1 and z=2 (different distances)
        points_3d = np.array([
            [0, 0, 1],
            [0, 0, 2],
        ])
        rotation = np.eye(3)
        translation = np.array([0, 0, 0])
        focal_px = 1000
        principal_point = (640, 360)

        points_2d = project_points(
            points_3d, rotation, translation, focal_px, principal_point
        )

        # Both should project to principal point (x=0, y=0 in camera coords)
        assert np.allclose(points_2d, [[640, 360]], atol=1e-6)
