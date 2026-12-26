"""tools/drawn_street.py: is the geometry right? The pictures themselves are only looked at."""

import numpy as np

from tools import drawn_street as tool


def test_camera_is_a_rotation_and_sees_what_is_ahead():
    rotation, translation = pose = tool.camera(0.5, 1.5, 1.0, -4, 10)
    np.testing.assert_allclose(rotation @ rotation.T, np.eye(3), atol=1e-12)
    assert np.isclose(np.linalg.det(rotation), 1)
    np.testing.assert_allclose(-rotation.T @ translation, [0.5, 1.5, 1.0])
    ahead, behind = tool.project(pose, np.array([[0.5, 0, 6.0], [0.5, 0, -3.0]]))
    assert np.isfinite(ahead).all() and np.isnan(behind).all()
    left, right = tool.project(pose, np.array([[1.5, 1, 8.0], [-0.5, 1, 8.0]]))
    assert left[0] < right[0]  # x points to the left


def test_marker_error_is_the_distance_on_the_road():
    pose = tool.camera(0.2, 1.5, 1.0, 0, 10)
    assert tool.marker_error(tool.project(pose, tool.DRAIN), pose) < 1e-6
    moved = tool.project(pose, tool.DRAIN + [0.3, 0, 0.4])
    assert np.isclose(tool.marker_error(moved, pose), 0.5)
