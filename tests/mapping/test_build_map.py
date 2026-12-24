"""Runs the real pycolmap on a synthetic lane. Only ALIKED and LightGlue are faked."""

import json

import numpy as np
import pytest

from mapping import build_map
from mapping.anchor import write_hazards
from mapping.bundle import load_bundle, parse_bundle_path
from mapping.reconstruct import walk_size

DAY = "2026-12-25"
DRAIN = np.array([(-0.4, 0, 6), (0.2, 0, 6), (0.2, 0, 7.5), (-0.4, 0, 7.5)])


def quiet(_):
    pass


def test_map_is_metric_and_loads(lane, lane_photos, tmp_path):
    out = build_map(lane_photos, tmp_path / "maps" / "synthetic" / "v1", captured_on=DAY, log=quiet)
    assert [p.name for p in out.parent.iterdir()] == ["v1"]  # no temporary folder left

    # Without a person's confirmation the map must not load.
    with pytest.raises(FileNotFoundError, match="nobody has confirmed"):
        load_bundle(out)
    drain = {
        "id": "synthetic-01",
        "outlines": [
            {"photo": lane.names[i], "px": lane.project(i, DRAIN)[0].tolist()} for i in (0, 3, 5)
        ],
        "confirmed_by": "synthetic test",
        "confirmed_at": DAY,
    }
    (tmp_path / "drains.json").write_text(json.dumps([drain]))
    write_hazards(tmp_path / "drains.json", out, log=quiet)
    loaded = load_bundle(out)

    # The drain keeps its real size through the whole chain.
    [hazard] = loaded.hazards
    sides = np.linalg.norm(np.diff(hazard.outline_m, axis=0), axis=1)
    np.testing.assert_allclose(sides, [0.6, 1.5, 0.6], atol=0.03)
    assert hazard.anchor_spread_m < 0.05

    assert (loaded.info.id, loaded.info.version, loaded.info.captured_on) == ("synthetic", 1, DAY)
    assert loaded.info.lat is None
    assert loaded.features.keys() == set(lane.names)

    images = {i.name: i for i in loaded.reconstruction.images.values()}
    centres = np.array([images[name].projection_center() for name in lane.names])
    np.testing.assert_allclose(centres[:, 1], lane.centres[:, 1], atol=0.03)
    distances = np.linalg.norm(centres - centres[0], axis=1)
    truth = np.linalg.norm(lane.centres - lane.centres[0], axis=1)
    np.testing.assert_allclose(distances, truth, atol=0.05)
    walk = json.loads((out / "manifest.json").read_text())["stats"]["walk_m"]
    np.testing.assert_allclose(walk, walk_size(lane.centres), atol=0.1)

    # Every keypoint leads to the right 3D point: road points must land on y = 0.
    is_road = lane.points[:, 1] == 0
    heights = []
    for name, image in images.items():
        ids = loaded.features[name].descriptors[:, 0].astype(int)
        for point_id, point in zip(ids, image.points2D, strict=True):
            if is_road[point_id] and point.has_point3D():
                heights.append(loaded.reconstruction.point3D(point.point3D_id).xyz[1])
    assert len(heights) > 200
    assert np.percentile(np.abs(heights), 90) < 0.05


def test_walk_size_is_measured_on_the_ground_in_any_direction():
    corners = np.array([[0, 1.4, 0], [6, 1.6, 8], [6 - 1.6, 1.5, 8 + 1.2], [-1.6, 1.5, 1.2]])
    np.testing.assert_allclose(walk_size(corners), [10, 2], atol=1e-9)


def test_existing_map_is_never_overwritten(lane_photos, tmp_path):
    out = tmp_path / "synthetic" / "v1"
    out.mkdir(parents=True)
    with pytest.raises(FileExistsError, match="use v2"):
        build_map(lane_photos, out, captured_on=DAY, log=quiet)


def test_missing_date_is_asked_for_not_guessed(lane_photos, tmp_path):
    with pytest.raises(ValueError, match="captured_on"):
        build_map(lane_photos, tmp_path / "synthetic" / "v1", log=quiet)


def test_photos_that_do_not_match_give_a_clear_error(lane_photos, tmp_path, monkeypatch):
    from locate import features

    monkeypatch.setattr(features, "match", lambda a, b: np.empty((0, 2), np.int64))
    with pytest.raises(ValueError, match="no two photos match"):
        build_map(lane_photos, tmp_path / "synthetic" / "v1", captured_on=DAY, log=quiet)


def test_bundle_path():
    assert parse_bundle_path("maps/lane01/v12") == ("lane01", 12)
    with pytest.raises(ValueError, match="maps/<map_id>"):
        parse_bundle_path("maps/lane01")
