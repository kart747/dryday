import numpy as np
import pytest
import torch

from core.types import Features
from locate import features


class FakeExtractor:
    """Returns three fixed keypoints instead of running ALIKED."""

    def extract(self, image, resize):
        assert image.shape[0] == 3 and float(image.max()) <= 1
        assert resize == 1024
        points = torch.tensor([[[10.5, 5.5], [90.5, 5.5], [100.0, 50.0]]])
        return {"keypoints": points, "descriptors": torch.arange(12.0).reshape(1, 3, 4)}


@pytest.fixture
def fake_extractor(monkeypatch):
    monkeypatch.setenv("DRYDAY_DEVICE", "cpu")
    monkeypatch.setattr(features, "_extractor", lambda device: FakeExtractor())


IMAGE = np.full((50, 100, 3), 255, np.uint8)


def test_extract_shapes(fake_extractor):
    f = features.extract(IMAGE)
    assert f.keypoints.shape == (3, 2)
    assert f.descriptors.shape == (3, 4)
    assert f.image_size == (100, 50)


def test_mask_keeps_only_true_pixels_and_their_descriptors(fake_extractor):
    mask = np.zeros((50, 100), bool)
    mask[:, 50:] = True
    f = features.extract(IMAGE, mask)
    # The last point sits exactly on the photo's edge and must not crash.
    np.testing.assert_allclose(f.keypoints, [[90.5, 5.5], [100, 50]])
    np.testing.assert_allclose(f.descriptors[:, 0], [4, 8])


def test_mask_that_hides_everything_gives_no_features(fake_extractor):
    assert len(features.extract(IMAGE, np.zeros((50, 100), bool))) == 0


@pytest.mark.parametrize(
    "image", [np.zeros((5, 5), np.uint8), np.zeros((5, 5, 4), np.uint8), np.zeros((5, 5, 3))]
)
def test_wrong_image_is_rejected(image):
    with pytest.raises(ValueError, match="RGB uint8"):
        features.extract(image)


def test_wrong_mask_size_is_rejected():
    with pytest.raises(ValueError, match="mask shape"):
        features.extract(IMAGE, np.ones((100, 50), bool))


def test_match_with_no_features_needs_no_model():
    none = Features(np.empty((0, 2), np.float32), np.empty((0, 128), np.float32), (100, 50))
    some = Features(np.ones((4, 2), np.float32), np.ones((4, 128), np.float32), (100, 50))
    assert features.match(none, some).shape == (0, 2)
    assert features.match(some, none).shape == (0, 2)


@pytest.mark.gpu
def test_real_models_recover_a_known_shift():
    """Synthetic scene, cropped twice, so the true offset between crops is known."""
    if not torch.cuda.is_available():
        pytest.skip("no CUDA")
    rng = np.random.default_rng(0)
    scene = np.full((700, 1000, 3), 128, np.uint8)
    for _ in range(400):
        x, y = rng.integers(0, 960), rng.integers(0, 660)
        w, h = rng.integers(10, 80, 2)
        scene[y : y + h, x : x + w] = rng.integers(0, 255, 3)
    a, b = features.extract(scene[:600, :800]), features.extract(scene[60:660, 100:900])
    pairs = features.match(a, b)
    assert len(pairs) > 200
    shift = a.keypoints[pairs[:, 0]] - b.keypoints[pairs[:, 1]]
    np.testing.assert_allclose(np.median(shift, axis=0), [100, 60], atol=1)
