"""The review page's server on a SYNTHETIC lane. No real drain, person or confirmation."""

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from core.types import Features
from mapping.bundle import write_features
from tests.mapping.conftest import HEIGHT, WIDTH, lane, true_map  # noqa: F401  (fixtures)
from tools import review_drains as tool

DRAIN = np.array([(-0.4, 0, 6), (0.2, 0, 6), (0.2, 0, 7.5), (-0.4, 0, 7.5)], float)


def client(session):
    return TestClient(tool.create_app(session), base_url="http://localhost")


def save_photo(path, size=(WIDTH, HEIGHT), exif=None):
    Image.new("RGB", size).save(path, **({"exif": exif} if exif else {}))


@pytest.fixture
def photos(lane, tmp_path):  # noqa: F811
    folder = tmp_path / "photos"
    folder.mkdir()
    for name in lane.names:
        save_photo(folder / name)
    return folder


@pytest.fixture
def bundle_dir(true_map, tmp_path):  # noqa: F811
    folder = tmp_path / "maps" / "synthetic" / "v1"
    (folder / "sfm").mkdir(parents=True)
    true_map.write(folder / "sfm")
    empty = Features(np.empty((0, 2), np.float32), np.empty((0, 128), np.float32), (WIDTH, HEIGHT))
    write_features(folder / "features.h5", {i.name: empty for i in true_map.images.values()})
    manifest = {"id": "synthetic", "version": 1, "captured_on": "2026-12-25"}
    (folder / "manifest.json").write_text(json.dumps(manifest))
    return folder


def drain(lane, shift=0.0, **changes):  # noqa: F811
    outlines = [
        {"photo": lane.names[i], "px": lane.project(i, DRAIN + [dx, 0, 0])[0].tolist()}
        for i, dx in ((0, 0.0), (3, shift))
    ]
    return {
        "id": "drain-01",
        "landmark": None,
        "outlines": outlines,
        "confirmed_by": "synthetic test",
        "confirmed_at": "2026-12-25",
    } | changes


# ---- the page itself


def test_page_and_photos_are_served_but_nothing_else(photos):
    (photos / "secret.txt").write_text("no")
    page = client(tool.MarksSession(photos))
    assert "DryDay" in page.get("/").text
    assert page.get("/photo/synthetic_00.png").status_code == 200
    assert page.get("/photo/secret.txt").status_code == 404
    assert page.get("/photo/..%2Fsecret.txt").status_code == 404


def test_other_websites_cannot_reach_it(photos):
    app = tool.create_app(tool.MarksSession(photos))
    assert TestClient(app, base_url="http://evil.example").get("/api/session").status_code == 400


def test_sizes_are_after_exif_rotation(tmp_path):
    exif = Image.Exif()
    exif[0x0112] = 6  # turned a quarter
    save_photo(tmp_path / "turned.jpg", (400, 300), exif)
    session = client(tool.MarksSession(tmp_path)).get("/api/session").json()
    assert session["photos"] == [{"name": "turned.jpg", "size": [300, 400]}]


# ---- marks


def test_marks_are_saved_and_loaded_again(lane, photos):  # noqa: F811
    page = client(tool.MarksSession(photos))
    assert page.get("/api/session").json()["saved"] is None
    answer = page.post("/api/save", json=lane.marks())
    assert answer.status_code == 200, answer.text
    assert json.loads((photos / "marks.json").read_text()) == lane.marks()
    assert page.get("/api/session").json()["saved"] == lane.marks()


@pytest.mark.parametrize("mistake", ["no distance", "one photo", "same photo", "two spots", "outside"])
def test_a_mistake_in_marks_keeps_the_old_file(lane, photos, mistake):  # noqa: F811
    page = client(tool.MarksSession(photos))
    page.post("/api/save", json=lane.marks())
    before = (photos / "marks.json").read_text()
    data = lane.marks()
    if mistake == "no distance":
        data["scale"]["distance_m"] = None
    elif mistake == "one photo":
        data["scale"]["a"] = data["scale"]["a"][:1]
    elif mistake == "same photo":
        data["scale"]["a"] = [data["scale"]["a"][0]] * 2
    elif mistake == "two spots":
        data["road_points"] = data["road_points"][:2]
    else:
        data["scale"]["a"][0]["px"] = [WIDTH + 5, 10]
    answer = page.post("/api/save", json=data)
    assert answer.status_code == 422 and answer.json()["message"]
    assert (photos / "marks.json").read_text() == before
    assert not list(photos.glob(".*"))


# ---- drains


def test_drains_become_hazards(lane, photos, bundle_dir):  # noqa: F811
    page = client(tool.DrainsSession(photos, bundle_dir))
    answer = page.post("/api/save", json=[drain(lane)])
    assert answer.status_code == 200, answer.text
    hazard = json.loads((bundle_dir / "hazards.json").read_text())[0]
    np.testing.assert_allclose(hazard["outline_m"], DRAIN, atol=1e-3)
    assert hazard["confirmed_by"] == "synthetic test"
    assert page.get("/api/session").json()["saved"][0]["id"] == "drain-01"


@pytest.mark.parametrize("missing", [{"confirmed_by": " "}, {"confirmed_by": ""}, {"confirmed_at": ""}])
def test_nobody_confirmed_so_nothing_is_written(lane, photos, bundle_dir, missing):  # noqa: F811
    page = client(tool.DrainsSession(photos, bundle_dir))
    assert page.post("/api/save", json=[drain(lane, **missing)]).status_code == 422
    assert not (photos / "drains.json").exists()
    assert not (bundle_dir / "hazards.json").exists()


def test_check_explains_and_writes_nothing(lane, photos, bundle_dir):  # noqa: F811
    page = client(tool.DrainsSession(photos, bundle_dir))
    good = page.post("/api/check", json=drain(lane))
    assert good.status_code == 200 and "0.60, 1.50, 0.60, 1.50 m" in good.json()["message"]
    bad = page.post("/api/check", json=drain(lane, shift=0.3))
    assert bad.status_code == 422 and "disagree by 0.30 m" in bad.json()["message"]
    assert not (photos / "drains.json").exists()
    assert not (bundle_dir / "hazards.json").exists()


def test_rejected_drain_keeps_the_clicks_but_not_the_hazard(lane, photos, bundle_dir):  # noqa: F811
    session = tool.DrainsSession(photos, bundle_dir)
    answer = client(session).post("/api/save", json=[drain(lane, shift=0.3)])
    assert answer.status_code == 422 and "disagree" in answer.json()["message"]
    assert answer.json()["version"] == session.version() != "none"
    assert not (bundle_dir / "hazards.json").exists()


def test_replacing_confirmed_drains_asks_and_names_the_lost_ones(lane, photos, bundle_dir):  # noqa: F811
    page = client(tool.DrainsSession(photos, bundle_dir))
    page.post("/api/save", json=[drain(lane)])
    before = (bundle_dir / "hazards.json").read_text()
    renamed = [drain(lane, id="drain-02")]
    answer = page.post("/api/save", json=renamed)
    assert answer.status_code == 409 and "REMOVES drain-01" in answer.json()["message"]
    assert (bundle_dir / "hazards.json").read_text() == before
    assert page.post("/api/save?replace=true", json=renamed).status_code == 200
    assert json.loads((bundle_dir / "hazards.json").read_text())[0]["id"] == "drain-02"


def test_wrong_photo_folder_is_refused(photos, bundle_dir):
    save_photo(photos / "synthetic_03.png", (WIDTH // 2, HEIGHT // 2))
    with pytest.raises(ValueError, match="sizes differ.*synthetic_03"):
        tool.DrainsSession(photos, bundle_dir)
    (photos / "synthetic_03.png").unlink()
    with pytest.raises(ValueError, match="not in .*synthetic_03"):
        tool.DrainsSession(photos, bundle_dir)


# ---- truth


@pytest.fixture
def truth(lane, photos, bundle_dir, tmp_path):  # noqa: F811
    client(tool.DrainsSession(photos, bundle_dir)).post("/api/save", json=[drain(lane)])
    tests = tmp_path / "tests"
    tests.mkdir()
    for name in ("query_0.png", "query_1.png"):
        save_photo(tests / name)
    return tool.TruthSession(tests, bundle_dir, tmp_path / "splits.json")


def truth_data(lane, px=None):  # noqa: F811
    px = px or lane.project(0, DRAIN)[0].tolist()
    common = {"nearby_drains": [], "marked_by": "synthetic test"}
    return {
        "about": "Synthetic, for a test",
        "photos": [
            {"photo": "query_0.png", "set": "tarp", "scene": "a", "drains": {"drain-01": px}} | common,
            {"photo": "query_1.png", "set": "other_street", "scene": "b", "drains": {}} | common,
        ],
    }


def test_truth_is_saved_and_only_code_picks_the_halves(lane, truth):  # noqa: F811
    from eval.splits import assign_halves, read_splits

    page = client(truth)
    assert page.get("/api/session").json()["drains"] == [{"id": "drain-01", "landmark": None}]
    data = truth_data(lane)
    data["photos"][0]["half"] = "tune"
    assert page.post("/api/save", json=data).status_code == 200
    assert {photo.half for photo in read_splits(truth.target).photos} == {None}

    split = assign_halves(read_splits(truth.target))
    truth.target.write_text(split.model_dump_json())
    assert page.post("/api/save", json=data).status_code == 200
    assert read_splits(truth.target) == split


def test_truth_mistakes_are_refused(lane, truth):  # noqa: F811
    page = client(truth)
    a, b, c, d = lane.project(0, DRAIN)[0].tolist()
    middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]
    for px in ([a, b, c], [a, c, b, d], [a, middle, b, c]):
        answer = page.post("/api/save", json=truth_data(lane, px))
        assert answer.status_code == 422 and "4 corners in order" in answer.json()["message"]
    unknown = truth_data(lane)
    unknown["photos"][0]["nearby_drains"] = ["drain-99"]
    assert "no such drain" in page.post("/api/save", json=unknown).json()["message"]
    unsigned = truth_data(lane)
    unsigned["photos"][1]["marked_by"] = " "
    assert "who marked it" in page.post("/api/save", json=unsigned).json()["message"]
    assert not truth.target.exists()


def test_a_map_photo_is_never_a_test_photo(truth, photos, bundle_dir):
    with pytest.raises(ValueError, match="never go into the map"):
        tool.TruthSession(photos, bundle_dir, truth.target)
