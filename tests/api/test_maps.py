import json

import h5py
import pytest

HAZARD = {
    "id": "synthetic-01",
    "type": "open_drain",
    "outline_m": [[0, 0, 1], [1, 0, 1], [1, 0, 2]],
    "anchor_spread_m": 0.01,
    "source_photos": ["synthetic_00.png"],
    "confirmed_by": "synthetic test",
    "confirmed_at": "2026-12-25",
}


@pytest.fixture
def add_map(tmp_path):
    """Write an empty SYNTHETIC bundle that the real load_bundle accepts."""

    def add(map_id, version=1, lat=None, lon=None, confirmed=True):
        import pycolmap

        folder = tmp_path / "maps" / map_id / f"v{version}"
        (folder / "sfm").mkdir(parents=True)
        pycolmap.Reconstruction().write(folder / "sfm")
        h5py.File(folder / "features.h5", "w").close()
        manifest = {"id": map_id, "version": version, "captured_on": "2026-12-25", "lat": lat, "lon": lon}
        (folder / "manifest.json").write_text(json.dumps(manifest))
        if confirmed:
            (folder / "hazards.json").write_text(json.dumps([HAZARD]))
        return folder

    return add


def test_no_maps_folder_is_an_empty_list(make_client):
    client = make_client()
    assert client.get("/v1/maps").json() == []
    assert client.get("/v1/maps/near", params={"lat": 0, "lon": 0}).json() is None


def test_lists_loaded_maps_with_null_gps(make_client, add_map):
    add_map("synthetic")
    client = make_client()
    assert client.get("/v1/maps").json() == [
        {"id": "synthetic", "version": 1, "captured_on": "2026-12-25", "lat": None, "lon": None}
    ]
    assert client.get("/healthz").json()["maps_loaded"] == 1


def test_newest_version_wins_by_number(make_client, add_map):
    add_map("synthetic", 9)
    add_map("synthetic", 10)
    assert [m["version"] for m in make_client().get("/v1/maps").json()] == [10]


def test_unconfirmed_or_broken_maps_are_left_out(make_client, add_map, caplog):
    add_map("good")
    add_map("unconfirmed", confirmed=False)
    (add_map("broken") / "manifest.json").write_text("{")
    assert [m["id"] for m in make_client().get("/v1/maps").json()] == ["good"]
    assert "nobody has confirmed" in caplog.text


def test_unconfirmed_new_version_keeps_the_confirmed_one(make_client, add_map):
    add_map("synthetic", 1)
    add_map("synthetic", 2, confirmed=False)
    assert [m["version"] for m in make_client().get("/v1/maps").json()] == [1]


def test_near_picks_the_closest_and_skips_maps_without_gps(make_client, add_map):
    add_map("no-gps")
    add_map("origin", lat=0.0, lon=0.0)
    add_map("far", lat=10.0, lon=10.0)
    client = make_client()
    near = lambda lat, lon: client.get("/v1/maps/near", params={"lat": lat, "lon": lon}).json()["id"]
    assert near(1, 1) == "origin"
    assert near(9, 9) == "far"


def test_near_measures_across_the_date_line(make_client, add_map):
    add_map("fiji", lat=0.0, lon=179.9)
    add_map("west", lat=0.0, lon=-170.0)
    near = make_client().get("/v1/maps/near", params={"lat": 0, "lon": -179.9}).json()
    assert near["id"] == "fiji"


@pytest.mark.parametrize("lat, lon", [(91, 0), (0, 181), ("nan", 0), ("", 0)])
def test_near_rejects_impossible_positions(make_client, lat, lon):
    assert make_client().get("/v1/maps/near", params={"lat": lat, "lon": lon}).status_code == 422
