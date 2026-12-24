"""Tests for locate.pipeline.localize."""

import numpy as np
import pytest

from core.types import Hazard, MapInfo, Quality
from locate.pipeline import localize


@pytest.fixture
def synthetic_image():
    """A small RGB uint8 image."""
    return np.random.randint(0, 256, (480, 640, 3), dtype=np.uint8)


@pytest.fixture
def mock_map_bundle(tmp_path):
    """A mock map bundle with no features or hazards."""
    from pathlib import Path
    from unittest.mock import Mock

    info = MapInfo(id="test", version=1, captured_on="2026-12-25")
    bundle = Mock()
    bundle.info = info
    bundle.path = tmp_path
    bundle.hazards = []
    bundle.features = {}
    bundle.reconstruction = Mock()
    bundle.reconstruction.points3D = {}
    bundle.reconstruction.images = {}
    return bundle


def test_localize_no_matches(synthetic_image, mock_map_bundle):
    """Refuse when there are no features to match or extract fails on noise."""
    result = localize(synthetic_image, mock_map_bundle)
    assert result.status == "refused"
    # Random noise may either fail to extract features or extract but match nothing
    assert result.reason in ("extract_failed", "too_few_matches")
    assert result.map == mock_map_bundle.info


def test_localize_missing_focal_length(synthetic_image, mock_map_bundle):
    """Accept missing focal_px and use an estimate."""
    # This will fail to match, but the focal length should not cause an exception
    result = localize(synthetic_image, mock_map_bundle, focal_px=None)
    assert result.status == "refused"
    assert result.map == mock_map_bundle.info


def test_localize_with_focal_length(synthetic_image, mock_map_bundle):
    """Accept explicit focal length."""
    result = localize(synthetic_image, mock_map_bundle, focal_px=1000.0)
    assert result.status == "refused"
    assert result.map == mock_map_bundle.info


def test_localize_use_mask_true(synthetic_image, mock_map_bundle):
    """Localize with use_mask=True (skips if mask unavailable)."""
    result = localize(synthetic_image, mock_map_bundle, use_mask=True)
    assert result.status == "refused"
    assert result.map == mock_map_bundle.info


def test_localize_use_mask_false(synthetic_image, mock_map_bundle):
    """Localize with use_mask=False."""
    result = localize(synthetic_image, mock_map_bundle, use_mask=False)
    assert result.status == "refused"
    assert result.map == mock_map_bundle.info


def test_localize_result_id_format(synthetic_image, mock_map_bundle):
    """Result ID should be r_<4 hex chars>."""
    result = localize(synthetic_image, mock_map_bundle)
    assert result.result_id.startswith("r_")
    assert len(result.result_id) == 6  # r_ + 4 chars


def test_localize_message_always_set(synthetic_image, mock_map_bundle):
    """Message should always be set."""
    result = localize(synthetic_image, mock_map_bundle)
    assert result.message is not None
    assert isinstance(result.message, str)


def test_localize_timing_always_set(synthetic_image, mock_map_bundle):
    """Timing should always be set."""
    result = localize(synthetic_image, mock_map_bundle)
    assert result.timing_ms is not None
    assert result.timing_ms.mask >= 0
    assert result.timing_ms.match >= 0
    assert result.timing_ms.pose >= 0


def test_localize_quality_set_on_refusal(synthetic_image, mock_map_bundle):
    """Quality should be set even when refused."""
    result = localize(synthetic_image, mock_map_bundle)
    assert result.status == "refused"
    assert result.quality is not None


def test_localize_hazards_empty_on_refusal(synthetic_image, mock_map_bundle):
    """Hazards should be empty on refusal."""
    result = localize(synthetic_image, mock_map_bundle)
    assert result.status == "refused"
    assert result.hazards == []
    assert result.nearby_hazards == []


def test_localize_nearby_hazards_in_result(synthetic_image, mock_map_bundle):
    """nearby_hazards should be in the result."""
    result = localize(synthetic_image, mock_map_bundle)
    assert hasattr(result, "nearby_hazards")
    assert isinstance(result.nearby_hazards, list)
