import pytest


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


def test_confirmed_new_version_that_fails_hides_the_old_one(make_client, add_map, caplog):
    # The old version may lack drains that a person confirmed in the new one.
    add_map("synthetic", 1)
    (add_map("synthetic", 2) / "features.h5").write_bytes(b"damaged")
    assert make_client().get("/v1/maps").json() == []
    assert "v2" in caplog.text


def test_a_looping_link_does_not_stop_the_api(make_client, add_map, tmp_path):
    add_map("good")
    (tmp_path / "maps" / "loop").mkdir()
    try:
        (tmp_path / "maps" / "loop" / "v1").symlink_to("v1")
    except OSError:
        pytest.skip("cannot create links here")  # Windows without developer mode
    assert [m["id"] for m in make_client().get("/v1/maps").json()] == ["good"]


@pytest.mark.parametrize("lat", [float("nan"), float("inf"), 1297.0])
def test_near_skips_maps_with_impossible_gps(make_client, add_map, lat):
    add_map("a-damaged", lat=lat, lon=0.0)
    add_map("good", lat=1.0, lon=1.0)
    near = make_client().get("/v1/maps/near", params={"lat": 1, "lon": 1})
    assert near.json()["id"] == "good"
