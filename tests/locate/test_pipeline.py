"""SYNTHETIC scene with fake models. The pose, the gate and the projection are the real ones."""

from types import SimpleNamespace

import numpy as np
import pytest

from core.types import (
    MESSAGE_DRAIN,
    MESSAGE_NEARBY,
    MESSAGE_NO_DRAIN,
    MESSAGE_REFUSED,
    Features,
    Hazard,
    MapInfo,
)
from locate import features, mask, match
from locate.match import MapMatches
from locate.pipeline import localize

WIDTH, HEIGHT, FOCAL = 1024, 768, 770.0
IMAGE = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
ROTATION = np.diag([-1.0, -1.0, 1.0])  # level camera looking along +z, map y is up
TRANSLATION = np.array([0, 1.5, 0])  # 1.5 m above the road


def project(points):
    camera = points @ ROTATION.T + TRANSLATION
    return FOCAL * camera[:, :2] / camera[:, 2:] + [WIDTH / 2, HEIGHT / 2]


def drain(z):
    outline = [(-0.4, 0, z), (0.4, 0, z), (0.4, 0, z + 1), (-0.4, 0, z + 1)]
    return Hazard(
        id="synthetic", type="open_drain", outline_m=outline, anchor_spread_m=0.05,
        source_photos=["a", "b"], confirmed_by="synthetic", confirmed_at="2026-12-25",
    )  # fmt: skip


@pytest.fixture
def scene(monkeypatch):
    """Returns run(good, wrong, hazards): matches that fit the camera, and matches that do not."""

    def run(good=120, wrong=0, hazards=(), region=None, seed=0, **options):
        rng = np.random.default_rng(seed)
        n = 40000
        points = np.c_[
            rng.choice([-2.5, 2.5], n) + rng.normal(0, 0.15, n),
            rng.uniform(0.8, 5, n),
            rng.uniform(3, 25, n),
        ]
        pixels = project(points)
        low, high = region or ((0, 0), (WIDTH, HEIGHT))
        seen = ((pixels > low) & (pixels < high)).all(1)
        points, pixels = points[seen][: good + wrong], pixels[seen][: good + wrong]
        assert len(points) == good + wrong
        pixels = pixels + rng.normal(0, 0.5, pixels.shape)
        pixels[good:] = rng.uniform((1, 1), (WIDTH - 1, HEIGHT - 1), (wrong, 2))
        ids = np.arange(len(points))
        found = MapMatches(ids, pixels, points, np.ones(len(points), np.int64))
        query = Features(pixels.astype(np.float32), np.zeros((len(ids), 1)), (WIDTH, HEIGHT))
        monkeypatch.setattr(features, "extract", lambda image, mask=None: query)
        monkeypatch.setattr(match, "match_to_map", lambda query, bundle: found)
        monkeypatch.setattr(mask, "keep_mask", lambda image: np.ones(image.shape[:2], bool))
        info = MapInfo(id="synthetic", version=1, captured_on="2026-12-25")
        bundle = SimpleNamespace(info=info, hazards=list(hazards))
        return localize(IMAGE, bundle, focal_px=FOCAL, **options)

    return run


def test_a_good_photo_shows_the_drain_in_the_right_place(scene):
    result = scene(hazards=[drain(6)])
    assert (result.status, result.message, result.reason) == ("located", MESSAGE_DRAIN, None)
    truth = project(np.array(drain(6).outline_m))
    np.testing.assert_allclose(result.hazards[0].outline_px, truth, atol=8)
    assert result.quality.camera_height_m == pytest.approx(1.5, abs=0.05)


def test_no_drain_in_view_never_sounds_safe(scene):
    assert scene().message == MESSAGE_NO_DRAIN


def test_a_drain_behind_the_person_is_mentioned(scene):
    result = scene(hazards=[drain(-3)])
    assert result.hazards == [] and len(result.nearby_hazards) == 1
    assert result.message == MESSAGE_NEARBY


def test_a_lookalike_street_is_refused(scene):
    """Many matches, but few fit one camera. Only the ones that fit may count as evidence."""
    result = scene(good=15, wrong=185, hazards=[drain(6)])
    assert (result.status, result.message) == ("refused", MESSAGE_REFUSED)
    assert result.reason == "too_few_inliers"
    assert result.quality.inliers < 30 and result.hazards == []


@pytest.mark.parametrize("good, wrong", [(15, 45), (20, 60), (25, 75), (25, 125), (40, 200)])
def test_wrong_matches_never_count_as_evidence(scene, good, wrong):
    """The cases from issue #15. All of them got through when every match counted."""
    result = scene(good=good, wrong=wrong, hazards=[drain(6)])
    assert (result.status, result.hazards) == ("refused", [])


def test_the_ratio_is_the_share_of_matches_that_fit(scene):
    result = scene(good=60, wrong=240)
    assert result.quality.inlier_ratio == pytest.approx(0.2, abs=0.03)
    assert (result.status, result.reason) == ("refused", "too_few_inlier_ratio")


def test_wrong_matches_do_not_fill_grid_cells(scene):
    """All real evidence is in one corner, the wrong matches are everywhere."""
    result = scene(good=100, wrong=60, region=((0, 0), (WIDTH / 4, HEIGHT / 4)))
    assert result.quality.cells < 4
    assert result.status == "refused"


@pytest.mark.parametrize("good", [0, 3])
def test_almost_no_matches_is_a_refusal_not_a_crash(scene, good):
    result = scene(good=good)
    assert (result.status, result.reason) == ("refused", "too_few_inliers")


def test_a_broken_mask_is_never_skipped_silently(scene, monkeypatch):
    """Without the mask, mirrored buildings in the water count as evidence."""
    scene()

    def broken(image):
        raise RuntimeError("no model")

    monkeypatch.setattr(mask, "keep_mask", broken)
    bundle = SimpleNamespace(info=None, hazards=[])
    with pytest.raises(RuntimeError, match="no model"):
        localize(IMAGE, bundle)


@pytest.mark.parametrize("use_mask", [True, False])
def test_use_mask_decides_whether_the_mask_reaches_extract(scene, monkeypatch, use_mask):
    scene()
    got, extract = [], features.extract
    monkeypatch.setattr(
        features, "extract", lambda image, mask=None: got.append(mask) or extract(image)
    )
    info = MapInfo(id="synthetic", version=1, captured_on="2026-12-25")
    localize(IMAGE, SimpleNamespace(info=info, hazards=[]), use_mask=use_mask)
    assert (got[0] is not None) == use_mask
