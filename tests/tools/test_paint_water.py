"""Painted water on SYNTHETIC pictures, with a stand-in for the mask model."""

import json

import numpy as np
import pytest
from PIL import Image

from eval.splits import read_splits
from mapping.capture import load_photo, read_info
from tools import paint_water as tool

HEIGHT, WIDTH, EDGE = 400, 300, 240  # ground starts at row EDGE
DRAIN = [[100.0, 300.0], [160.0, 300.0], [170.0, 340.0], [90.0, 340.0]]


def street():
    """Grey wall with a red stripe 40 to 60 px above the ground, and a grey road."""
    image = np.full((HEIGHT, WIDTH, 3), 150, np.uint8)
    image[EDGE - 60 : EDGE - 40] = [250, 20, 20]
    image[EDGE:] = 110
    return image


def ground():
    mask = np.zeros((HEIGHT, WIDTH), bool)
    mask[EDGE:] = True
    return mask


@pytest.fixture(autouse=True)
def model(monkeypatch):
    """Sees ground below EDGE, in upright photos only."""

    def class_mask(image, names):
        assert names == tool.GROUND and image.shape == (HEIGHT, WIDTH, 3)
        return ground()

    monkeypatch.setattr(tool, "class_mask", class_mask)


def redness(image):
    return image[..., 0].astype(int) - image[..., 1]


def test_the_wall_is_mirrored_and_the_dry_part_stays():
    image = street()
    painted = tool.paint(image, tool.water_cover(ground(), []), seed=1)
    assert (painted[: EDGE - 5] == image[: EDGE - 5]).all()
    red = redness(painted).mean(axis=1)
    assert red[EDGE + 45 : EDGE + 55].min() > 120  # the stripe, as far below the edge
    assert red[EDGE + 5 : EDGE + 30].max() < 60 and red[EDGE + 75 :].max() < 60


def test_the_drain_disappears_under_the_water():
    cover = tool.water_cover(ground(), [DRAIN])
    open_drain = street()
    open_drain[300:340, 100:160] = 0
    with_drain, without = (tool.paint(i, cover, seed=1).astype(int) for i in (open_drain, street()))
    # The drain makes the ground a little darker on average, and so the mud.
    assert (with_drain - without)[300:340, 100:160].std() < 2


def test_an_outline_is_covered_even_where_the_model_sees_no_ground():
    cover = tool.water_cover(np.zeros((HEIGHT, WIDTH), bool), [DRAIN])
    assert (cover[302:338, 102:158] == 1).all() and cover[:290].max() == 0


def test_dark_photos_get_dark_water():
    cover = tool.water_cover(ground(), [])
    day, dusk = (tool.paint(i, cover, seed=1)[-20:].mean() for i in (street(), street() // 5))
    assert dusk < day / 3


def test_a_photo_without_water_is_unchanged():
    image = street()
    assert (tool.paint(image, np.zeros((HEIGHT, WIDTH), np.float32), seed=1) == image).all()


def save_phone_photo(path):
    """Stored sideways like a phone does, with focal length, date and place."""
    exif = Image.Exif()
    exif[0x0112], exif[0x0110] = 6, "Synthetic Phone"
    exif.get_ifd(0x8769).update({0xA405: 26, 0x9003: "2026:12:25 10:00:00"})
    exif.get_ifd(0x8825).update({1: "N", 2: (12.0, 58.0, 0.0), 3: "E", 4: (77.0, 35.0, 0.0)})
    Image.fromarray(street()).rotate(90, expand=True).save(path, exif=exif, quality=95)


@pytest.mark.parametrize("suffix", [".jpg", ".png"])
def test_size_direction_and_exif_stay(tmp_path, suffix):
    source, target = tmp_path / f"a{suffix}", tmp_path / f"b{suffix}"
    if suffix == ".jpg":
        save_phone_photo(source)
    else:
        Image.fromarray(street()).save(source)
    before = read_info(source)
    assert before.size == (WIDTH, HEIGHT)
    assert tool.paint_file(source, target, [DRAIN]) == pytest.approx(0.4, abs=0.02)

    after = read_info(target)
    fields = ("size", "focal_px", "camera_model", "taken_on", "lat", "lon")
    assert [getattr(after, f) for f in fields] == [getattr(before, f) for f in fields]
    assert (before.focal_px is not None) == (suffix == ".jpg")
    with Image.open(target) as image:
        assert "SYNTHETIC" in image.getexif()[0x0131]
    dry = slice(0, EDGE - 5)
    assert np.abs(load_photo(target)[dry].astype(int) - load_photo(source)[dry]).max() < 20


# ---- splits.json


def entry(name, **changes):
    return {
        "photo": name, "set": "tarp", "scene": "spot-1", "drains": {"drain-01": DRAIN},
        "nearby_drains": ["drain-02"], "marked_by": "synthetic test", "half": "test",
    } | changes  # fmt: skip


@pytest.fixture
def splits(tmp_path):
    save_phone_photo(tmp_path / "a.jpg")
    save_phone_photo(tmp_path / "dusk.jpg")
    path = tmp_path / "splits.json"
    photos = [entry("a.jpg"), entry("dusk.jpg", set="dusk", scene="spot-2", half=None)]
    about = {"about": "SYNTHETIC", "map_id": "synthetic", "photos": photos}
    path.write_text(json.dumps(about))
    return path


def test_only_tarp_photos_get_a_copy_and_an_entry(tmp_path, splits):
    before = read_splits(splits).photos
    assert tool.paint_all(tmp_path, splits) == []
    photos = read_splits(splits).photos
    assert photos[:2] == before and len(photos) == 3
    copy = before[0].model_copy(update={"photo": "a_painted.jpg", "set": "painted_water"})
    assert photos[2] == copy
    assert (tmp_path / "a_painted.jpg").exists() and not (tmp_path / "dusk_painted.jpg").exists()


def test_a_second_run_changes_nothing(tmp_path, splits):
    tool.paint_all(tmp_path, splits)
    files = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert tool.paint_all(tmp_path, splits) == []
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == files


def test_a_file_nobody_listed_is_never_overwritten(tmp_path, splits):
    (tmp_path / "a_painted.jpg").write_bytes(b"mine")
    before = splits.read_text()
    assert "a_painted.jpg" in tool.paint_all(tmp_path, splits)[0]
    assert (tmp_path / "a_painted.jpg").read_bytes() == b"mine" and splits.read_text() == before


def test_a_photo_without_ground_is_reported_and_not_listed(tmp_path, splits, monkeypatch):
    monkeypatch.setattr(tool, "class_mask", lambda image, names: np.zeros(image.shape[:2], bool))
    data = json.loads(splits.read_text())
    data["photos"][0]["drains"] = {}
    splits.write_text(json.dumps(data))
    before = splits.read_text()
    assert "a.jpg" in tool.paint_all(tmp_path, splits)[0]
    assert not (tmp_path / "a_painted.jpg").exists() and splits.read_text() == before
