"""Synthetic cameras and a synthetic drain. No real drain or confirmation is involved."""

import json
import re
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from mapping import anchor
from mapping.anchor import AnchorError, ConfirmedDrain
from mapping.marks import MarksError, pixel_ray

DRAIN = np.array([(-0.4, 0, 6), (0.2, 0, 6), (0.2, 0, 7.5), (-0.4, 0, 7.5)], float)


def outline(lane, photo, corners=DRAIN, shift=(0, 0)):
    px, inside = lane.project(photo, corners)
    assert inside.all()
    return {"photo": lane.names[photo], "px": (px + shift).tolist()}


def entry(outlines, **changes):
    return {
        "id": "synthetic-01",
        "landmark": "synthetic blue shutter",
        "outlines": outlines,
        "confirmed_by": "synthetic test",
        "confirmed_at": "2026-12-25",
    } | changes


def drain(outlines, **changes):
    return ConfirmedDrain.model_validate(entry(outlines, **changes))


def test_contract_example_is_accepted():
    contract = (Path(__file__).parents[2] / "CONTRACT.md").read_text(encoding="utf-8")
    examples = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", contract, re.S)]
    example = next(e for e in examples if "outlines" in e)
    assert ConfirmedDrain.model_validate(example).model_dump(mode="json") == example


def test_drain_lands_where_it_is(lane, true_map):
    hazard = anchor.anchor_drain(true_map, drain([outline(lane, i) for i in (0, 3, 5)]))
    np.testing.assert_allclose(hazard.outline_m, DRAIN, atol=1e-3)
    assert hazard.anchor_spread_m < 1e-3
    assert hazard.source_photos == [lane.names[i] for i in (0, 3, 5)]
    assert (hazard.type, hazard.confirmed_by) == ("open_drain", "synthetic test")


def test_other_start_corner_direction_and_extra_corner_still_agree(lane, true_map):
    middle = (DRAIN[0] + DRAIN[1]) / 2
    other = np.array([DRAIN[2], DRAIN[1], middle, DRAIN[0], DRAIN[3]])
    hazard = anchor.anchor_drain(true_map, drain([outline(lane, 0), outline(lane, 3, other)]))
    assert hazard.anchor_spread_m < 1e-3


def test_outline_comes_from_the_closest_view(lane, true_map):
    moved = DRAIN + [0.05, 0, 0]
    hazard = anchor.anchor_drain(true_map, drain([outline(lane, 0, moved), outline(lane, 5)]))
    np.testing.assert_allclose(hazard.outline_m, DRAIN, atol=1e-3)
    assert hazard.anchor_spread_m == pytest.approx(0.05, abs=1e-3)


@pytest.mark.parametrize("gap, accepted", [(0.14, True), (0.16, False)])
def test_spread_limit(lane, true_map, gap, accepted):
    marked = drain([outline(lane, 0), outline(lane, 3, DRAIN + [gap, 0, 0])])
    if accepted:
        assert anchor.anchor_drain(true_map, marked).anchor_spread_m == pytest.approx(gap, abs=2e-3)
    else:
        with pytest.raises(AnchorError, match="disagree by 0.16 m"):
            anchor.anchor_drain(true_map, marked)


def test_drain_above_road_level_is_caught(lane, true_map):
    raised = DRAIN + [0, 0.35, 0]
    with pytest.raises(AnchorError, match="disagree"):
        anchor.anchor_drain(true_map, drain([outline(lane, i, raised) for i in (0, 3)]))


def test_photos_from_one_spot_cannot_check_each_other(lane, true_map):
    lane.centres[1] = lane.centres[0] + [0.2, 0, 0]
    lane.rotations[1] = lane.rotations[0]
    import pycolmap

    image = next(i for i in true_map.images.values() if i.name == lane.names[1])
    true_map.frames[image.frame_id].rig_from_world = pycolmap.Rigid3d(
        pycolmap.Rotation3d(lane.rotations[1]), -lane.rotations[1] @ lane.centres[1]
    )
    with pytest.raises(AnchorError, match="only 0.20 m apart"):
        anchor.anchor_drain(true_map, drain([outline(lane, i) for i in (0, 1)]))


def test_bad_outlines_are_refused(lane, true_map):
    good = outline(lane, 0)

    def refused(other, reason):
        with pytest.raises(AnchorError, match=reason):
            anchor.anchor_drain(true_map, drain([good, *other]))

    name = lane.names[3]
    refused([], "at least 2 photos")
    refused([good], "two outlines")
    refused([{"photo": "gone.jpg", "px": good["px"]}], "not in the map: gone.jpg")
    refused([{"photo": name, "px": [[100, 10], [200, 10], [150, 20]]}], "not on the road")
    refused([{"photo": name, "px": [[100, 700], [200, 700], [150, 900]]}], "outside")
    refused([outline(lane, 3, DRAIN[[0, 2, 1, 3]])], "crosses itself")
    refused([outline(lane, 3, DRAIN[0] + (DRAIN - DRAIN[0]) * 0.05)], "cm2")


def test_a_person_must_be_named(lane):
    outlines = [outline(lane, 0), outline(lane, 3)]
    for change in ({"confirmed_by": ""}, {"confirmed_at": ""}, {"confirmed_at": "yesterday"}):
        with pytest.raises(ValidationError):
            drain(outlines, **change)
    with pytest.raises(ValidationError):
        ConfirmedDrain.model_validate({"id": "x", "outlines": outlines})


def test_pixel_the_lens_model_cannot_undo_is_a_clear_error(true_map):
    camera = true_map.cameras[1]
    camera.params = [*camera.params[:3], -0.3]
    with pytest.raises(MarksError, match="too close to the edge"):
        pixel_ray(next(iter(true_map.images.values())), (0, 0))


@pytest.fixture
def bundle_dir(true_map, tmp_path):
    folder = tmp_path / "maps" / "synthetic" / "v1"
    (folder / "sfm").mkdir(parents=True)
    true_map.write(folder / "sfm")
    return folder


def test_one_bad_drain_stops_the_whole_file(lane, bundle_dir, tmp_path):
    good = entry([outline(lane, 0), outline(lane, 3)])
    far_off = entry([outline(lane, 0), outline(lane, 3, DRAIN + [0.5, 0, 0])], id="synthetic-02")
    path = tmp_path / "drains.json"
    path.write_text(json.dumps([good, far_off]))
    with pytest.raises(AnchorError, match="synthetic-02: .*disagree"):
        anchor.write_hazards(path, bundle_dir)
    assert [p.name for p in bundle_dir.iterdir()] == ["sfm"]

    for drains, reason in ([], "no drains"), ([good, good], "used twice"):
        path.write_text(json.dumps(drains))
        with pytest.raises(AnchorError, match=reason):
            anchor.write_hazards(path, bundle_dir)


def test_written_file_is_never_replaced_by_accident(lane, bundle_dir, tmp_path):
    from core.types import Hazard

    path = tmp_path / "drains.json"
    path.write_text(json.dumps([entry([outline(lane, 0), outline(lane, 3)])]))
    out = anchor.write_hazards(path, bundle_dir)
    assert Hazard.model_validate(json.loads(out.read_text())[0]).id == "synthetic-01"
    assert anchor.photos_in_map(anchor.load_map(bundle_dir)) == lane.names
    with pytest.raises(FileExistsError, match="--replace"):
        anchor.write_hazards(path, bundle_dir)
    anchor.write_hazards(path, bundle_dir, replace=True)
    assert [p.name for p in bundle_dir.glob("*hazards*")] == ["hazards.json"]
