"""SYNTHETIC test photos of the synthetic lane. No real photo, drain or person is involved."""

import json

import numpy as np
import pytest
from PIL import Image

from core.types import Hazard, HazardView, MapBundle, MapInfo
from tests.mapping.conftest import (  # noqa: F401  (lane and true_map are fixtures)
    HEIGHT,
    WIDTH,
    Lane,
    fake_match,
    lane,
    look,
    true_map,
)

DRAIN = np.array([(-0.4, 0, 6), (0.2, 0, 6), (0.2, 0, 7.5), (-0.4, 0, 7.5)], float)


def view(cameras, i, corners=DRAIN, drain_id="synthetic-01"):
    """The drain as camera i sees it, the way the app would return it."""
    px = [tuple(p) for p in cameras.project(i, corners)[0].tolist()]
    return HazardView(id=drain_id, outline_px=px, danger_zone_px=px, direction="")


@pytest.fixture
def hazard():
    return Hazard(
        id="synthetic-01",
        type="open_drain",
        outline_m=DRAIN.tolist(),
        anchor_spread_m=0.0,
        source_photos=["synthetic_00.png", "synthetic_03.png"],
        confirmed_by="synthetic test",
        confirmed_at="2026-12-25",
    )


@pytest.fixture
def query(lane):  # noqa: F811
    """Eight cameras that are not in the map, all facing the drain."""
    centres = np.array([[0.2 * (i % 3 - 1), 1.45 + 0.02 * i, 0.3 * i] for i in range(8)])
    rotations = [look(c, [0.1 * (i % 2), 0.8, c[2] + 5]) for i, c in enumerate(centres)]
    return Lane(lane.points, centres, rotations, [f"query_{i}.png" for i in range(8)])


@pytest.fixture
def bundle(lane, true_map, hazard, tmp_path):  # noqa: F811
    features = {name: lane.features(i) for i, name in enumerate(lane.names)}
    info = MapInfo(id="synthetic", version=1, captured_on="2026-12-25")
    return MapBundle(info, tmp_path, [hazard], features, true_map)


@pytest.fixture
def fake_features(query, monkeypatch):
    """ALIKED and LightGlue replaced by known geometry. Pixel (0, 0) says which camera it is."""
    from locate import features

    monkeypatch.setattr(features, "extract", lambda image, mask=None: query.features(image[0, 0, 0]))
    monkeypatch.setattr(features, "match", fake_match)


def photo_of(i):
    image = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
    image[0, 0] = i
    return image


@pytest.fixture
def test_set(query, tmp_path):
    """Six photos of the lane and two of another street, with splits.json next to them."""
    folder = tmp_path / "test_photos"
    folder.mkdir()
    exif = Image.Exif()
    exif[0x8769] = {0xA405: 26}  # focal length, 35 mm equivalent
    entries = []
    for i, name in enumerate(query.names):
        Image.fromarray(photo_of(i)).save(folder / name, exif=exif)
        other = i >= 6
        entries.append({
            "photo": name,
            "set": "other_street" if other else "tarp",
            "scene": f"spot-{i}",
            "drains": {} if other else {"synthetic-01": view(query, i).outline_px},
            "nearby_drains": [],
            "marked_by": "synthetic test",
        })
    splits = tmp_path / "splits.json"
    splits.write_text(json.dumps({"about": "SYNTHETIC", "map_id": "synthetic", "photos": entries}))
    return folder, splits
