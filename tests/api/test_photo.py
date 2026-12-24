"""Reading an uploaded photo. All pictures here are SYNTHETIC."""

import io

import numpy as np
import pytest
from PIL import Image

from api.photo import UnreadablePhoto, read_photo
from mapping.capture import load_photo, read_info

EXIF_IFD, FOCAL_35MM, ORIENTATION = 0x8769, 0xA405, 0x0112

# The first bytes of an iPhone photo file. HEIC is refused until we add a decoder.
HEIC_START = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic"


def picture(focal_35mm=None, orientation=None, mode="RGB", kind="JPEG", size=(80, 60)):
    """A photo file whose left half is dark and right half is bright."""
    pixels = np.zeros((size[1], size[0], 3), np.uint8)
    pixels[:, size[0] // 2 :] = 220
    exif = Image.Exif()
    if orientation:
        exif[ORIENTATION] = orientation
    if focal_35mm is not None:
        exif.get_ifd(EXIF_IFD)[FOCAL_35MM] = focal_35mm
    file = io.BytesIO()
    Image.fromarray(pixels).convert(mode).save(file, kind, exif=exif)
    return file.getvalue()


@pytest.mark.parametrize("orientation", [None, 1, 3, 6, 8])
def test_reads_a_photo_exactly_like_the_evaluation_does(tmp_path, orientation):
    """Otherwise the measured accuracy would not describe this API."""
    path = tmp_path / "synthetic.jpg"
    path.write_bytes(picture(26, orientation))
    image, focal_px = read_photo(path.read_bytes())
    np.testing.assert_array_equal(image, load_photo(path))
    assert focal_px == read_info(path).focal_px


def test_a_rotated_photo_is_turned_upright():
    image, _ = read_photo(picture(orientation=6))
    assert image.shape == (80, 60, 3) and image.dtype == np.uint8
    assert image[:30].mean() < 20 and image[50:].mean() > 200


def test_focal_length_is_in_original_pixels():
    # 80 x 60 has a diagonal of 100 px, a 35 mm frame has one of 43.27 mm.
    assert read_photo(picture(26))[1] == pytest.approx(60.09, abs=0.01)


@pytest.mark.parametrize("focal_35mm", [None, 0, "wide"])
def test_no_usable_focal_length_is_none(focal_35mm):
    image, focal_px = read_photo(picture(focal_35mm))
    assert focal_px is None and image.shape == (60, 80, 3)


@pytest.mark.parametrize("mode, kind", [("L", "JPEG"), ("CMYK", "JPEG"), ("RGBA", "PNG"), ("P", "PNG")])
def test_other_colour_modes_become_rgb(mode, kind):
    assert read_photo(picture(mode=mode, kind=kind))[0].shape == (60, 80, 3)


@pytest.mark.parametrize("data", [b"", b"not a photo", picture()[:-200], picture(kind="PNG")[:60], HEIC_START])
def test_a_file_that_is_not_a_whole_photo_is_unreadable(data):
    with pytest.raises(UnreadablePhoto):
        read_photo(data)


def test_a_small_file_that_unpacks_to_a_huge_picture_is_unreadable(monkeypatch):
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1000)  # Pillow refuses above twice this
    with pytest.raises(UnreadablePhoto):
        read_photo(picture())
