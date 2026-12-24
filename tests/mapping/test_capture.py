import numpy as np
import pytest
from PIL import Image, ImageFilter

from mapping import capture


def noise(size=(400, 300), seed=0):
    return Image.fromarray(
        np.random.default_rng(seed).integers(0, 255, (size[1], size[0], 3), np.uint8)
    )


def save_with_exif(path, orientation=1, gps=True):
    exif = Image.Exif()
    exif[0x0110] = "SyntheticPhone"
    exif[0x0112] = orientation
    exif.get_ifd(0x8769).update({0x9003: "2026:12:25 09:30:00", 0xA405: 26})
    if gps:
        exif.get_ifd(0x8825).update({1: "S", 2: (12.0, 30.0, 0.0), 3: "E", 4: (77.0, 0.0, 36.0)})
    noise().save(path, exif=exif)


def test_info_from_exif(tmp_path):
    save_with_exif(tmp_path / "a.jpg")
    info = capture.read_info(tmp_path / "a.jpg")
    assert info.size == (400, 300)
    assert info.focal_px == pytest.approx(26 / 43.267 * 500, rel=1e-3)  # diagonal is 500 px
    assert (info.camera_model, info.taken_on) == ("SyntheticPhone", "2026-12-25")
    assert (info.lat, info.lon) == pytest.approx((-12.5, 77.01))


def test_rotated_photo_has_upright_size_and_pixels(tmp_path):
    save_with_exif(tmp_path / "a.jpg", orientation=6)
    assert capture.read_info(tmp_path / "a.jpg").size == (300, 400)
    assert capture.load_photo(tmp_path / "a.jpg").shape == (400, 300, 3)


def test_info_without_exif_is_none_not_a_guess(tmp_path):
    noise().save(tmp_path / "a.png")
    info = capture.read_info(tmp_path / "a.png")
    assert (info.focal_px, info.taken_on, info.lat, info.lon) == (None, None, None, None)


def test_blurred_photo_is_found_unless_it_has_marks():
    images = {f"{i}.jpg": noise(seed=i) for i in range(4)}
    images["soft.jpg"] = noise(seed=9).filter(ImageFilter.GaussianBlur(3))
    scores = {name: capture.sharpness(np.array(image)) for name, image in images.items()}
    assert capture.find_blurred(scores) == ["soft.jpg"]
    assert capture.find_blurred(scores, keep={"soft.jpg"}) == []


def test_heic_is_refused_with_advice(tmp_path):
    (tmp_path / "a.HEIC").touch()
    with pytest.raises(ValueError, match="convert HEIC"):
        capture.list_photos(tmp_path)


def test_list_photos_ignores_other_files(tmp_path):
    for name in ["b.JPG", "a.png", "marks.json"]:
        (tmp_path / name).touch()
    assert [p.name for p in capture.list_photos(tmp_path)] == ["a.png", "b.JPG"]
