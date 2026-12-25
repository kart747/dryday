"""The whole evaluation on SYNTHETIC photos, with a stand-in for locate.pipeline."""

import json
import sys
from types import SimpleNamespace

import pytest

import locate
from core.types import LocalizeResult, Quality
from eval import run_eval
from eval.splits import SplitsError, assign_halves, read_splits
from tests.eval.conftest import DRAIN, view

QUALITY = {"inlier_ratio": 0.7, "cells": 9, "uncertainty_m": 0.1, "camera_height_m": 1.5}


@pytest.fixture
def pipeline(query, bundle, monkeypatch):
    """Right on lane photos with 200 inliers. Accepts other streets with 35."""
    calls = []

    def localize(image, given, focal_px=None, use_mask=True):
        i = int(image[0, 0, 0])
        calls.append((i, use_mask))
        shift = 0 if use_mask else 0.8  # stands in for reflections pulling the answer away
        shift += 0.2 if focal_px is None else 0
        return LocalizeResult(
            status="located",
            hazards=[view(query, i, DRAIN + [shift, 0, 0])],
            quality=Quality(inliers=200 if i < 6 else 35, **QUALITY),
            message="",
        )

    fake = SimpleNamespace(localize=localize)
    monkeypatch.setitem(sys.modules, "locate.pipeline", fake)
    monkeypatch.setattr(locate, "pipeline", fake, raising=False)
    monkeypatch.setattr(run_eval, "load_bundle", lambda path: bundle)
    monkeypatch.setenv("DRYDAY_DEVICE", "cpu")
    return calls


@pytest.fixture
def command(test_set, monkeypatch):
    def run(*args):
        monkeypatch.setattr(sys, "argv", ["run_eval", *map(str, args), "--splits", str(test_set[1])])
        run_eval.main()

    return run


def test_split_tune_report(test_set, pipeline, fake_features, tmp_path, command):
    folder, splits_path = test_set
    with pytest.raises(FileNotFoundError, match="Tune"):
        command("report", folder, tmp_path)
    command("split")
    splits = read_splits(splits_path)
    numbers = {h: {int(p.photo[6]) for p in splits.half(h)} for h in ("tune", "test")}

    command("tune", folder, tmp_path)
    assert {i for i, _ in pipeline} == numbers["tune"]  # the test half stays unseen
    frozen = json.loads((tmp_path / "gate.json").read_text())
    assert frozen["limits"]["inliers"] == 40  # just enough to refuse the other street
    assert (frozen["wrong_before"], frozen["wrong_after"]) == (1, 0)
    with pytest.raises(FileExistsError, match="frozen"):
        command("tune", folder, tmp_path)

    pipeline.clear()
    command("report", folder, tmp_path)
    assert {i for i, _ in pipeline} == numbers["test"]
    versions = json.loads((tmp_path / "results.json").read_text())["versions"]
    assert [o["wrong"] for o in versions["Full DryDay"]] == [None] * 4
    street = next(o for o in versions["Full DryDay"] if o["set"] == "other_street")
    assert (street["located"], street["reason"]) == (False, "tuned_gate")
    report = (tmp_path / "report.md").read_text()
    assert "**Test photos:** SYNTHETIC" in report
    assert "| Full DryDay | 3 of 3 (100%) | 0.00 m | 0.00 m | 0 of 4 |" in report
    assert "| 3D without masking | 3 of 3 (100%) | 0.80 m | 0.80 m | 3 of 4 |" in report
    assert "| Full DryDay, focal length unknown | 3 of 3 (100%) | 0.20 m | 0.20 m | 0 of 4 |" in report
    assert "4 of 4 photos say theirs in EXIF" in report
    assert "| other_street (must refuse) | none | no marker shown | no marker shown | 0 of 1 |" in report


def test_no_tuning_tests_every_photo(test_set, pipeline, fake_features, tmp_path, command):
    folder, splits_path = test_set
    everything = json.loads(splits_path.read_text())
    splits_path.write_text(json.dumps(everything | {"photos": everything["photos"][:5]}))
    command("split", "--no-tuning")
    with pytest.raises(SplitsError, match="--no-tuning"):
        command("tune", folder, tmp_path)

    # Photos added later are tested too, also when the flag is forgotten.
    done = json.loads(splits_path.read_text())["photos"]
    splits_path.write_text(json.dumps(everything | {"photos": done + everything["photos"][5:]}))
    command("split")
    assert {p.half for p in read_splits(splits_path).photos} == {"test"}

    assert not pipeline  # nothing has run, so nobody has seen a result yet
    command("report", folder, tmp_path)
    assert {i for i, _ in pipeline} == set(range(8))
    results = json.loads((tmp_path / "results.json").read_text())
    assert results["limits"] == {"inliers": 30, "inlier_ratio": 0.35, "cells": 4, "uncertainty_m": 0.5}
    report = (tmp_path / "report.md").read_text()
    assert "Nothing was tuned" in report and "Tuned on" not in report
    # The two other streets pass the start limits (35 inliers), and the report must say so.
    assert "| Full DryDay | 6 of 6 (100%) | 0.00 m | 0.00 m | 2 of 8 |" in report


def test_no_tuning_is_refused_after_a_normal_split(test_set, pipeline, tmp_path, command):
    folder, splits_path = test_set
    command("split")
    before = splits_path.read_text()
    with pytest.raises(SplitsError, match="already split for tuning"):
        command("split", "--no-tuning")
    assert not (tmp_path / "gate.json").exists()
    command("tune", folder, tmp_path)
    with pytest.raises(FileExistsError, match="already tuned"):
        command("split", "--no-tuning")
    assert splits_path.read_text() == before


def test_tuned_photos_cannot_be_tested(test_set, pipeline, tmp_path):
    folder, splits_path = test_set
    splits = assign_halves(read_splits(splits_path))
    splits_path.write_text(splits.model_dump_json())
    gate = tmp_path / "gate.json"
    limits = {"inliers": 30, "inlier_ratio": 0.35, "cells": 4, "uncertainty_m": 0.5}
    gate.write_text(json.dumps({"limits": limits, "tuned_on": [splits.half("test")[0].photo]}))
    with pytest.raises(SplitsError, match="tuned on photos in the test half"):
        run_eval.write_report(splits_path, folder, tmp_path, gate, tmp_path)


def test_mistakes_are_all_listed_before_anything_runs(test_set, bundle, lane):
    folder, splits_path = test_set
    photos = read_splits(splits_path).photos
    (folder / photos[1].photo).unlink()
    photos[0] = photos[0].model_copy(update={"photo": lane.names[0]})
    photos[2] = photos[2].model_copy(update={"drains": {"gone": [(0, 0), (9, 0), (9000, 9)]}})
    with pytest.raises(SplitsError) as error:
        run_eval.check_photos(photos, folder, bundle)
    for part in ("is in the map", "query_1.png is missing", "no such drain", "leaves the photo"):
        assert part in str(error.value)
