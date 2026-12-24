"""Tests for PnP pose estimation with focal length search and uncertainty."""

import numpy as np
import pycolmap
import pytest

from core.gate import evaluate
from core.types import Quality
from locate import pose


class TestLocalizeBasic:
    """Basic pose estimation tests."""

    def test_too_few_points_raises_error(self):
        """Need at least 4 correspondences."""
        kp = np.zeros((3, 2), np.float32)
        points_3d = np.zeros((3, 3), np.float32)
        with pytest.raises(ValueError, match="at least 4"):
            pose.localize(kp, points_3d, (640, 480))

    def test_simple_scene_with_noise(self):
        """Known pose recovery: 20 points with added noise."""
        rng = np.random.default_rng(0)

        # Points scattered on the road (y=0) in front of camera, z=3 to 10m
        points_3d = rng.uniform(-2, 2, (20, 3)).astype(np.float32)
        points_3d[:, 1] = 0  # On the road plane
        points_3d[:, 2] += 5  # 5 to 7 m away

        # Camera 1.5 m above road, looking horizontally
        R_true = np.eye(3, dtype=np.float32)
        t_true = np.array([0, -1.5, 0], dtype=np.float32)  # map to camera

        focal_true = 500.0
        principal = (320.0, 240.0)
        image_size = (640, 480)

        # Project with known pose
        points_cam = points_3d @ R_true.T + t_true
        z = points_cam[:, 2]
        kp_query = np.column_stack([
            focal_true * points_cam[:, 0] / z + principal[0],
            focal_true * points_cam[:, 1] / z + principal[1],
        ]).astype(np.float32)

        # Add small noise: 1.5 px at 1024 px, the size features are found at
        kp_query += rng.normal(0, 1.5 * 640 / 1024, kp_query.shape).astype(np.float32)

        # Localize with slightly wrong focal length
        R_est, t_est, f_est, num_inliers, uncertainty, _ = pose.localize(
            kp_query, points_3d, image_size, focal_px_initial=450.0
        )

        # Check results
        assert num_inliers >= 15
        assert 400 < f_est < 600  # Should be reasonably close
        assert uncertainty >= 0.0

    def test_many_points_fewer_outliers(self):
        """With more points and correct focal length, should get more inliers."""
        rng = np.random.default_rng(1)

        # 40 points on road
        points_3d = rng.uniform(-3, 3, (40, 3)).astype(np.float32)
        points_3d[:, 1] = 0
        points_3d[:, 2] += 4

        # Camera 1.5 m up, looking forward
        R_true = np.eye(3, dtype=np.float32)
        t_true = np.array([0, -1.5, 0], dtype=np.float32)

        focal_true = 500.0
        principal = (320.0, 240.0)
        image_size = (640, 480)

        # Project
        points_cam = points_3d @ R_true.T + t_true
        z = points_cam[:, 2]
        kp_query = np.column_stack([
            focal_true * points_cam[:, 0] / z + principal[0],
            focal_true * points_cam[:, 1] / z + principal[1],
        ]).astype(np.float32)

        # Add noise
        kp_query += rng.normal(0, 1.0, kp_query.shape).astype(np.float32)

        # With correct focal length initial guess
        R_est, t_est, f_est, num_inliers, uncertainty, _ = pose.localize(
            kp_query, points_3d, image_size, focal_px_initial=500.0
        )

        assert num_inliers >= 30  # Most should be inliers
        assert 480 < f_est < 520  # Should be very close


class TestEstimateUncertainty:
    """Test uncertainty estimation via re-solving."""

    def test_uncertainty_is_non_negative(self):
        """Uncertainty should always be >= 0."""
        rng = np.random.default_rng(2)

        # 25 points on road, z=4 to 6
        points_3d = rng.uniform(-2, 2, (25, 3)).astype(np.float32)
        points_3d[:, 1] = 0
        points_3d[:, 2] += 5

        # Camera setup
        R_true = np.eye(3, dtype=np.float32)
        t_true = np.array([0, -1.5, 0], dtype=np.float32)

        focal_true = 500.0
        principal = (320.0, 240.0)
        image_size = (640, 480)

        # Project
        points_cam = points_3d @ R_true.T + t_true
        z = points_cam[:, 2]
        kp_query = np.column_stack([
            focal_true * points_cam[:, 0] / z + principal[0],
            focal_true * points_cam[:, 1] / z + principal[1],
        ]).astype(np.float32)

        # Add moderate noise
        kp_query += rng.normal(0, 1.5, kp_query.shape).astype(np.float32)

        _, _, _, _, uncertainty, _ = pose.localize(
            kp_query, points_3d, image_size, focal_px_initial=500.0
        )

        assert uncertainty >= 0.0
        assert uncertainty < 10.0  # Should be reasonable


@pytest.mark.gpu
class TestLocalizeGPU:
    """GPU-dependent tests."""

    def test_camera_height_calculation(self):
        """Verify camera height from pose calculation."""
        from core.geometry import camera_height_from_pose

        rng = np.random.default_rng(3)

        # 30 points on road
        points_3d = rng.uniform(-3, 3, (30, 3)).astype(np.float32)
        points_3d[:, 1] = 0
        points_3d[:, 2] += 5

        # Known camera height 1.5 m
        R_true = np.eye(3, dtype=np.float32)
        t_true = np.array([0, -1.5, 0], dtype=np.float32)

        focal_true = 500.0
        principal = (320.0, 240.0)
        image_size = (640, 480)

        # Project
        points_cam = points_3d @ R_true.T + t_true
        z = points_cam[:, 2]
        kp_query = np.column_stack([
            focal_true * points_cam[:, 0] / z + principal[0],
            focal_true * points_cam[:, 1] / z + principal[1],
        ]).astype(np.float32)

        # Add noise
        kp_query += rng.normal(0, 1.0, kp_query.shape).astype(np.float32)

        R_est, t_est, f_est, num_inliers, uncertainty, _ = pose.localize(
            kp_query, points_3d, image_size, focal_px_initial=500.0
        )

        # Compute height from estimated pose
        height_est = camera_height_from_pose(R_est, t_est)

        assert num_inliers >= 20
        assert abs(height_est - 1.5) < 0.3  # Within 30 cm


@pytest.mark.parametrize("working_resolves", [0, 2, 44])
def test_failed_resolves_make_the_gate_refuse(monkeypatch, working_resolves):
    """SYNTHETIC. Too few re-solves must never look like a certain position."""
    rng = np.random.default_rng(0)
    points = np.c_[rng.uniform(-2, 2, 40), rng.uniform(1, 4, 40), rng.uniform(5, 12, 40)]
    in_camera = points * [-1, -1, 1] + [0, 1.5, 0]
    pixels = 700 * in_camera[:, :2] / in_camera[:, 2:] + [512, 384]
    solve, calls = pycolmap.estimate_and_refine_absolute_pose, []

    def fails_later(*args, **kwargs):
        calls.append(1)
        return solve(*args, **kwargs) if len(calls) <= 7 + working_resolves else None

    monkeypatch.setattr(pycolmap, "estimate_and_refine_absolute_pose", fails_later)
    uncertainty = pose.localize(pixels, points, (1024, 768), 700.0)[4]
    quality = Quality(
        inliers=40, inlier_ratio=1, cells=9, uncertainty_m=uncertainty, camera_height_m=1.5
    )
    assert not evaluate(quality).passed


@pytest.mark.parametrize("width", [1024, 4096])
def test_photo_size_does_not_change_the_decision(width):
    """SYNTHETIC. The same noisy view as a small and as a 12 MP photo. A fixed pixel limit
    refused the big one."""
    rng = np.random.default_rng(0)
    points = np.c_[rng.choice([-2.5, 2.5], 200), rng.uniform(1, 4, 200), rng.uniform(6, 20, 200)]
    in_camera = points * [-1, -1, 1] + [0, 1.5, 0]
    pixels = 770 * in_camera[:, :2] / in_camera[:, 2:] + [512, 384] + rng.normal(0, 2, (200, 2))
    scale = width // 1024
    size = (width, 768 * scale)
    inliers = pose.localize(pixels * scale, points, size, 770.0 * scale)[3]
    assert inliers > 0.7 * len(points)
