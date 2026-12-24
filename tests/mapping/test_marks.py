import json

import numpy as np
import pytest

from mapping import marks
from mapping.marks import Marks, MarksError

SIZE = (1024, 768)


def frame(rec, data):
    return marks.road_frame(rec, Marks.model_validate(data))


def test_triangulate_finds_the_spot(lane, true_map):
    for truth in [(-1.0, 0, 5), (1.3, 0, 8), (2.5, 2, 10)]:
        seen = [(m["photo"], m["px"]) for m in lane.spot(truth)]
        np.testing.assert_allclose(marks.triangulate(true_map, seen), truth, atol=1e-6)


def test_frame_of_a_metric_map_keeps_scale_and_road(lane, true_map):
    result = frame(true_map, lane.marks())
    assert result.scale == pytest.approx(1, abs=1e-6)
    assert np.linalg.det(result.rotation) == pytest.approx(1)
    # Origin under the first photo, y up, z along the walk.
    expected = lane.centres[0] * [0, 1, 0]
    np.testing.assert_allclose(result.apply(lane.centres[:1])[0], expected, atol=1e-6)
    np.testing.assert_allclose(result.apply([[0.3, 0, 7]])[0][1], 0, atol=1e-6)
    walked = result.apply(lane.centres)[-1] - result.apply(lane.centres)[0]
    assert walked[2] > 6


def test_scale_follows_the_tape(lane, true_map):
    data = lane.marks(distance_m=3.6)
    assert frame(true_map, data).scale == pytest.approx(1.2, abs=1e-6)


def test_wrong_tape_distance_is_caught_by_camera_height(lane, true_map):
    with pytest.raises(MarksError, match="above the road"):
        frame(true_map, lane.marks(distance_m=30))


def test_click_on_the_wrong_spot_is_an_error(lane, true_map):
    data = lane.marks()
    data["scale"]["a"][0]["px"][0] += 60
    with pytest.raises(MarksError, match="marks disagree"):
        frame(true_map, data)


def test_one_bad_road_spot_is_skipped(lane, true_map):
    data = lane.marks()
    data["road_points"][0][0]["px"][1] -= 80
    assert frame(true_map, data).road_spots == 5


def test_road_spots_in_a_line_are_refused(lane, true_map):
    data = lane.marks()
    data["road_points"] = [lane.spot((0.5, 0, z)) for z in (5, 6, 7, 8)]
    with pytest.raises(MarksError, match="in a line"):
        frame(true_map, data)


def test_spot_marked_on_a_wall_is_refused(lane, true_map):
    data = lane.marks()
    data["road_points"][0] = lane.spot((-2.2, 1.5, 7))
    with pytest.raises(MarksError, match="off a flat road"):
        frame(true_map, data)


def test_same_viewpoint_twice_is_refused(lane, true_map):
    # Photos 0 and 2 stand on the same side, so a far spot gives no depth.
    with pytest.raises(MarksError, match="almost the same direction"):
        far = lane.spot((-2.5, 1.5, 60), photos=[0, 2])
        marks.triangulate(true_map, [(m["photo"], m["px"]) for m in far])


def test_marks_only_in_photos_outside_the_map(lane, true_map):
    with pytest.raises(MarksError, match="2 different photos"):
        marks.triangulate(true_map, [("gone.jpg", (1, 1)), (lane.names[0], (1, 1))])


def test_read_marks_checks_names_and_pixels(lane, tmp_path):
    path = tmp_path / "marks.json"
    path.write_text(json.dumps(lane.marks()))
    sizes = dict.fromkeys(lane.names, SIZE)
    assert len(marks.read_marks(path, sizes).road_points) == 6
    with pytest.raises(MarksError, match="not in the folder"):
        marks.read_marks(path, {})
    with pytest.raises(MarksError, match="outside"):
        marks.read_marks(path, dict.fromkeys(lane.names, (100, 100)))
