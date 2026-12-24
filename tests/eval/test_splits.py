import json
import re
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from eval.splits import Splits, SplitsError, assign_halves, read_splits


def entry(name, **changes):
    square = [[1, 1], [9, 1], [9, 9], [1, 9]]
    return {
        "photo": name, "set": "tarp", "scene": name, "drains": {"d": square},
        "nearby_drains": [], "marked_by": "synthetic",
    } | changes


def splits(*photos):
    return Splits.model_validate({"about": "SYNTHETIC", "map_id": "m", "photos": photos})


def test_contract_example_is_accepted():
    contract = (Path(__file__).parents[2] / "CONTRACT.md").read_text(encoding="utf-8")
    examples = [json.loads(b) for b in re.findall(r"```json\n(.*?)```", contract, re.S)]
    example = next(e for e in examples if "photos" in e)
    assert Splits.model_validate(example).model_dump(mode="json") == example


def test_each_set_is_split_in_half_and_scenes_stay_whole():
    tarp = [entry(f"t{i}", scene=f"s{i}") for i in range(20)]
    painted = [entry(f"p{i}", scene=f"s{i}", set="painted_water") for i in range(20)]
    street = [entry(f"o{i}", set="other_street", drains={}) for i in range(7)]
    done = assign_halves(splits(*tarp, *painted, *street))
    assert Counter((p.set, p.half) for p in done.photos) == {
        ("tarp", "tune"): 10, ("tarp", "test"): 10,
        ("painted_water", "tune"): 10, ("painted_water", "test"): 10,
        ("other_street", "tune"): 3, ("other_street", "test"): 4,
    }
    halves = {p.photo: p.half for p in done.photos}
    assert all(halves[f"t{i}"] == halves[f"p{i}"] for i in range(20))


def test_later_photos_never_move_earlier_ones():
    first = assign_halves(splits(*[entry(f"t{i}") for i in range(5)]))
    more = [p.model_dump() for p in first.photos] + [entry(f"n{i}") for i in range(5)]
    second = assign_halves(splits(*more))
    assert second.photos[:5] == first.photos
    assert Counter(p.half for p in second.photos) == {"tune": 5, "test": 5}


@pytest.mark.parametrize("photos, reason", [
    ([entry("a"), entry("a")], "listed twice"),
    ([entry("a", scene="s", half="tune"), entry("b", scene="s", half="test")], "both halves"),
])
def test_unfair_files_are_refused(tmp_path, photos, reason):
    path = tmp_path / "splits.json"
    path.write_text(json.dumps({"about": "SYNTHETIC", "map_id": "m", "photos": photos}))
    with pytest.raises(SplitsError, match=reason):
        read_splits(path)


def test_truth_must_come_from_a_person():
    unsaid = [entry("a"), entry("a")]
    del unsaid[0]["drains"], unsaid[1]["nearby_drains"]
    for bad in (*unsaid, entry("a", nearby_drains=["d"]),
                entry("a", set="other_street", drains={}, nearby_drains=["d"]), entry("a", marked_by=""), entry("a", set="other_street"),
                entry("a", drains={"d": [[1, 1], [2, 2]]})):
        with pytest.raises(ValidationError):
            splits(bad)


def test_no_half_no_run():
    with pytest.raises(SplitsError, match="split command"):
        splits(entry("a", half="tune"), entry("b")).half("tune")
