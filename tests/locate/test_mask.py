from types import SimpleNamespace

import numpy as np
import pytest
import torch

from locate import mask


class FakeModel:
    """Calls dark pixels water and bright pixels building, at a quarter of the input size."""

    labels = {i: label for i, label in enumerate(sorted(mask.REMOVED) + ["building", "door "])}
    config = SimpleNamespace(id2label=labels)

    def __call__(self, pixel_values):
        self.size = tuple(pixel_values.shape[2:])
        small = pixel_values[:, 0, ::4, ::4]
        logits = torch.zeros(1, len(self.labels), *small.shape[1:])
        names = list(self.labels.values())
        logits[:, names.index("building")] = small
        logits[:, names.index("water")] = -small
        return SimpleNamespace(logits=logits)


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setenv("DRYDAY_DEVICE", "cpu")
    monkeypatch.setattr(mask, "_model", lambda device: fake)
    return fake


def test_water_is_removed_at_the_photos_own_size(model):
    image = np.zeros((960, 1280, 3), np.uint8)
    image[:480] = 255
    keep = mask.keep_mask(image)
    assert keep.shape == (960, 1280) and keep.dtype == bool
    assert keep[:470].all() and not keep[490:].any()
    assert model.size == (512, 683)


def test_a_very_wide_photo_stays_small(model):
    mask.keep_mask(np.zeros((500, 4000, 3), np.uint8))
    assert model.size == (128, 1024)


def test_a_class_the_model_does_not_have_is_an_error():
    with pytest.raises(ValueError, match="sky"):
        mask._class_ids(
            {i: label for i, label in enumerate(mask.REMOVED - {"sky"})}, mask.REMOVED
        )


@pytest.mark.parametrize("image", [np.zeros((5, 5), np.uint8), np.zeros((5, 5, 3))])
def test_wrong_image_is_rejected(image):
    with pytest.raises(ValueError, match="RGB uint8"):
        mask.keep_mask(image)


@pytest.mark.gpu
def test_real_model_removes_a_plain_sky():
    """Synthetic picture: blue gradient above, brick pattern below. Also checks the class names."""
    if not torch.cuda.is_available():
        pytest.skip("no CUDA")
    pytest.importorskip("transformers")
    image = np.zeros((600, 800, 3), np.uint8)
    image[:300] = np.linspace([90, 150, 230], [190, 215, 245], 300)[:, None]
    image[300:] = [150, 70, 50]
    image[300::20] = 200
    for row, y in enumerate(range(300, 600, 20)):
        image[y : y + 20, (row % 2) * 20 :: 40] = 200
    keep = mask.keep_mask(image)
    assert keep[:250].mean() < 0.1
    assert keep[350:].mean() > 0.9
