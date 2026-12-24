"""Tests for core.gate: safety evaluation."""

import math

import pytest

from core.gate import evaluate
from core.types import Quality


class TestGatePassing:
    """Gate passes when all criteria are met."""

    def test_all_criteria_met(self):
        """All quality metrics at good values pass the gate."""
        quality = Quality(
            inliers=100,
            inlier_ratio=0.8,
            cells=16,
            uncertainty_m=0.1,
            camera_height_m=1.5,
        )
        decision = evaluate(quality)
        assert decision.passed is True
        assert decision.reasons == []

    def test_at_minimum_thresholds(self):
        """Quality at minimum thresholds passes."""
        quality = Quality(
            inliers=30,
            inlier_ratio=0.25,
            cells=4,
            uncertainty_m=0.5,
            camera_height_m=0.8,
        )
        decision = evaluate(quality)
        assert decision.passed is True

    def test_at_maximum_thresholds(self):
        """Quality at maximum thresholds passes."""
        quality = Quality(
            inliers=1000,
            inlier_ratio=1.0,
            cells=16,
            uncertainty_m=0.5,
            camera_height_m=2.2,
        )
        decision = evaluate(quality)
        assert decision.passed is True

    def test_missing_metrics_fail(self):
        """None values (missing metrics) cause failure - no computed data."""
        quality = Quality(
            inliers=100,
            inlier_ratio=None,
            cells=10,
            uncertainty_m=None,
            camera_height_m=1.5,
        )
        decision = evaluate(quality)
        assert decision.passed is False
        assert "too_few_inlier_ratio" in decision.reasons
        assert "too_much_uncertainty" in decision.reasons


class TestGateFailing:
    """Gate fails when criteria are not met."""

    def test_too_few_inliers(self):
        """Too few inliers causes failure."""
        quality = Quality(inliers=29)
        decision = evaluate(quality)
        assert decision.passed is False
        assert "too_few_inliers" in decision.reasons

    def test_too_low_inlier_ratio(self):
        """Inlier ratio below 25% causes failure."""
        quality = Quality(inlier_ratio=0.24)
        decision = evaluate(quality)
        assert decision.passed is False
        assert "too_few_inlier_ratio" in decision.reasons

    def test_too_few_cells(self):
        """Grid coverage below 4 cells causes failure."""
        quality = Quality(cells=3)
        decision = evaluate(quality)
        assert decision.passed is False
        assert "too_few_cells" in decision.reasons

    def test_too_much_uncertainty(self):
        """Position uncertainty above 0.5m causes failure."""
        quality = Quality(uncertainty_m=0.51)
        decision = evaluate(quality)
        assert decision.passed is False
        assert "too_much_uncertainty" in decision.reasons

    def test_camera_too_low(self):
        """Camera below 0.8m causes failure."""
        quality = Quality(camera_height_m=0.79)
        decision = evaluate(quality)
        assert decision.passed is False
        assert "camera_height_out_of_range" in decision.reasons

    def test_camera_too_high(self):
        """Camera above 2.2m causes failure."""
        quality = Quality(camera_height_m=2.21)
        decision = evaluate(quality)
        assert decision.passed is False
        assert "camera_height_out_of_range" in decision.reasons

    def test_multiple_failures(self):
        """Multiple failed criteria all reported."""
        quality = Quality(
            inliers=10,
            inlier_ratio=0.1,
            cells=1,
            uncertainty_m=1.0,
            camera_height_m=3.0,
        )
        decision = evaluate(quality)
        assert decision.passed is False
        # All 5 reasons should be present
        assert "too_few_inliers" in decision.reasons
        assert "too_few_inlier_ratio" in decision.reasons
        assert "too_few_cells" in decision.reasons
        assert "too_much_uncertainty" in decision.reasons
        assert "camera_height_out_of_range" in decision.reasons
        assert len(decision.reasons) == 5

    def test_one_failure_among_good_values(self):
        """One failed criterion reported even if others are good."""
        quality = Quality(
            inliers=29,  # Just below threshold
            inlier_ratio=0.8,
            cells=16,
            uncertainty_m=0.1,
            camera_height_m=1.5,
        )
        decision = evaluate(quality)
        assert decision.passed is False
        assert decision.reasons == ["too_few_inliers"]


class TestGateEdgeCases:
    """Edge cases and boundary conditions."""

    def test_all_none_values(self):
        """All None values fail - no data was computed."""
        quality = Quality()
        decision = evaluate(quality)
        assert decision.passed is False
        assert len(decision.reasons) == 5  # All 5 criteria should report as missing

    def test_exactly_at_boundaries(self):
        """Test exact boundary values."""
        # At lower bounds
        quality = Quality(
            inliers=30, inlier_ratio=0.25, cells=4, uncertainty_m=0.5, camera_height_m=0.8
        )
        assert evaluate(quality).passed is True

        # At upper bounds
        quality = Quality(
            inliers=10000,
            inlier_ratio=1.0,
            cells=16,
            uncertainty_m=0.5,
            camera_height_m=2.2,
        )
        assert evaluate(quality).passed is True

        # Just below/above boundaries
        quality = Quality(inliers=29)
        assert evaluate(quality).passed is False

        quality = Quality(inlier_ratio=0.2499)
        assert evaluate(quality).passed is False

        quality = Quality(cells=3)
        assert evaluate(quality).passed is False

        quality = Quality(uncertainty_m=0.5001)
        assert evaluate(quality).passed is False

        quality = Quality(camera_height_m=0.7999)
        assert evaluate(quality).passed is False

        quality = Quality(camera_height_m=2.2001)
        assert evaluate(quality).passed is False

    def test_zero_values(self):
        """Zero values are caught appropriately."""
        quality = Quality(inliers=0)
        assert evaluate(quality).passed is False

        quality = Quality(inlier_ratio=0.0)
        assert evaluate(quality).passed is False

        quality = Quality(cells=0)
        assert evaluate(quality).passed is False

        quality = Quality(uncertainty_m=0.0)
        assert evaluate(quality).passed is True  # Zero uncertainty is good

        quality = Quality(camera_height_m=0.0)
        assert evaluate(quality).passed is False  # Too low

    def test_nan_values(self):
        """NaN values fail (computed but invalid)."""
        # NaN in inliers
        quality = Quality(
            inliers=float("nan"),
            inlier_ratio=0.5,
            cells=8,
            uncertainty_m=0.1,
            camera_height_m=1.5,
        )
        assert evaluate(quality).passed is False
        assert "too_few_inliers" in evaluate(quality).reasons

        # NaN in inlier_ratio
        quality = Quality(
            inliers=100,
            inlier_ratio=float("nan"),
            cells=8,
            uncertainty_m=0.1,
            camera_height_m=1.5,
        )
        assert evaluate(quality).passed is False
        assert "too_few_inlier_ratio" in evaluate(quality).reasons

        # NaN in camera_height
        quality = Quality(
            inliers=100,
            inlier_ratio=0.5,
            cells=8,
            uncertainty_m=0.1,
            camera_height_m=float("nan"),
        )
        assert evaluate(quality).passed is False
        assert "camera_height_out_of_range" in evaluate(quality).reasons
