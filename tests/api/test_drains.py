import io
import math
import sqlite3
from contextlib import closing

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from api import drains
from api.main import create_app

HERE = {"lat": 12.93, "lon": 77.58}
KEY = {"X-Review-Key": "test-key"}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DRYDAY_STUB", "1")
    monkeypatch.setenv("DRYDAY_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("DRYDAY_REVIEW_KEY", "test-key")
    return tmp_path / "reports"


@pytest.fixture
def client(folder):
    with TestClient(create_app(), client=("127.0.0.1", 50000)) as client:  # as through the tunnel
        yield client


def phone(n):
    return f"phone-{n:04d}"


def network(n):
    """Every phone in these tests is on its own network, unless a test says otherwise."""
    return {"cf-connecting-ip": f"203.0.113.{n}"}


def jpeg(size=(3000, 2000)):
    exif = Image.Exif()
    exif[0x010F] = "SecretPhoneMaker"
    exif.get_ifd(0x8825)[1] = "N"
    out = io.BytesIO()
    Image.new("RGB", size, "gray").save(out, "JPEG", exif=exif, comment=b"SecretComment")
    return out.getvalue()


def report(client, n=1, photo=None, headers=None, **more):
    files = {"photo": ("a.jpg", photo, "image/jpeg")} if photo else None
    return client.post(
        "/v1/drains", data={**HERE, "person": phone(n), **more}, files=files, headers=headers or network(n)
    )


def test_looking_at_an_empty_list_writes_nothing(client, folder):
    assert client.get("/v1/drains").json() == []
    assert client.get("/v1/review", headers=KEY).json() == []
    assert not folder.exists()


def test_a_report_is_listed_but_not_confirmed(client):
    made = report(client, side="left", heading=90)
    assert made.status_code == 200
    [drain] = client.get("/v1/drains").json()
    assert drain == made.json()
    assert (drain["trust"], drain["people"], drain["side"], drain["heading"]) == ("reported", 1, "left", 90)
    assert "phone-0001" not in client.get("/v1/drains").text


def test_three_phones_confirm_and_one_phone_can_not(client):
    drain = report(client, 1).json()["id"]
    for _ in range(5):
        assert report(client, 1, same_as=drain).json()["trust"] == "reported"
    assert report(client, 2, same_as=drain).json()["people"] == 2
    last = client.post(f"/v1/drains/{drain}/seen", json={"person": phone(3), "open": True}, headers=network(3)).json()
    assert (last["people"], last["trust"]) == (3, "confirmed")
    assert len(client.get("/v1/drains").json()) == 1


def test_covered_votes_never_remove_a_warning(client):
    drain = report(client, 1).json()["id"]
    client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY)
    for n in range(2, 9):
        client.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": False}, headers=network(n))
    [listed] = client.get("/v1/drains").json()
    assert (listed["trust"], listed["covered"]) == ("confirmed", 7)
    # It comes back to the reviewer, who can remove it.
    assert [d["id"] for d in client.get("/v1/review", headers=KEY).json()] == [drain]
    client.post(f"/v1/review/{drain}", json={"decision": "removed"}, headers=KEY)
    assert client.get("/v1/drains").json() == []
    assert report(client, 9, same_as=drain).status_code == 404


def test_one_of_three_phones_saying_covered_does_not_silence_the_warning(client):
    drain = report(client, 1).json()["id"]
    for n in (2, 3):
        client.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": True}, headers=network(n))
    after = client.post(f"/v1/drains/{drain}/seen", json={"person": phone(3), "open": False}, headers=network(3)).json()
    assert (after["trust"], after["people"], after["covered"]) == ("confirmed", 2, 1)
    [item] = client.get("/v1/review", headers=KEY).json()
    assert item["reviewed"] is False


def test_a_report_sent_again_is_one_drain(client):
    first = report(client, 1).json()["id"]
    assert report(client, 1).json()["id"] == first
    assert report(client, 2).json()["id"] != first  # another person is asked if it is the same
    client.post(f"/v1/review/{first}", json={"decision": "removed"}, headers=KEY)
    assert report(client, 1).json()["id"] != first


def test_a_reviewer_confirms(client):
    drain = report(client).json()["id"]
    assert client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY).json() == {"ok": True}
    assert client.get("/v1/drains").json()[0]["trust"] == "confirmed"
    assert client.get("/v1/review", headers=KEY).json() == []


def test_the_photo_is_only_for_the_reviewer_and_keeps_no_exif(client, folder):
    report(client, photo=jpeg())
    [item] = client.get("/v1/review", headers=KEY).json()
    [name] = item["photos"]
    assert client.get(f"/v1/review/photos/{name}").status_code == 403
    photo = client.get(f"/v1/review/photos/{name}", headers=KEY)
    with Image.open(io.BytesIO(photo.content)) as opened:
        assert max(opened.size) == 1600
        assert not opened.getexif()
    assert b"Secret" not in photo.content
    assert name not in client.get("/v1/drains").text


@pytest.mark.parametrize("name", ["drains.db", "..%2Fdrains.db", "nothing.jpg"])
def test_other_files_can_not_be_read(client, name):
    report(client, photo=jpeg((64, 64)))
    assert client.get(f"/v1/review/photos/{name}", headers=KEY).status_code == 404


@pytest.mark.parametrize("headers", [{}, {"X-Review-Key": "wrong"}, {"X-Review-Key": ""}])
def test_reviewing_needs_the_key(client, headers):
    drain = report(client).json()["id"]
    assert client.get("/v1/review", headers=headers).status_code == 403
    assert client.post(f"/v1/review/{drain}", json={"decision": "removed"}, headers=headers).status_code == 403
    assert len(client.get("/v1/drains").json()) == 1


def test_reviewing_is_off_without_a_key(client, monkeypatch):
    monkeypatch.setenv("DRYDAY_REVIEW_KEY", "")
    assert client.get("/v1/review", headers={"X-Review-Key": ""}).status_code == 403


@pytest.mark.parametrize(
    "bad", [{"lat": 91}, {"lon": "nan"}, {"person": "x"}, {"side": "middle"}, {"heading": 400}]
)
def test_bad_values_are_turned_away(client, bad):
    data = {**HERE, "person": phone(1), **bad}
    assert client.post("/v1/drains", data=data).status_code == 422
    assert client.get("/v1/drains").json() == []


def test_a_broken_photo_makes_no_drain(client):
    assert report(client, photo=b"not a photo").status_code == 422
    assert client.get("/v1/drains").json() == []


def test_a_side_without_a_direction_is_dropped(client):
    assert report(client, side="left").json()["side"] is None


def test_reports_are_kept_after_a_restart(client):
    drain = report(client).json()
    with TestClient(create_app()) as again:
        assert again.get("/v1/drains").json() == [drain]


def fill(tmp_path, count):
    """Made-up drains, 0.001 degrees apart, straight into the file."""
    store = drains.Store(tmp_path / "many")
    with store._open() as db:
        rows = [(f"d-{i}", 12.0 + i // 100 / 1000, 77.0 + i % 100 / 1000) for i in range(count)]
        db.executemany("INSERT INTO drains (id, lat, lon, review) VALUES (?, ?, ?, 'confirmed')", rows)
    app = FastAPI()
    app.include_router(drains.make_router(store))
    return TestClient(app)


def test_a_list_is_never_cut_short_silently(tmp_path, monkeypatch):
    monkeypatch.setattr(drains, "WHOLE_LIST", 250)
    client = fill(tmp_path, 251)
    assert client.get("/v1/drains").status_code == 413
    # Every drain is in exactly one cell.
    cells = [f"1200_{7700 + i}" for i in range(-1, 11)] + ["1199_7700", "1201_7700"]
    found = [d["id"] for d in client.get("/v1/drains", params={"cells": ",".join(cells)}).json()]
    assert len(found) == len(set(found)) == 251
    assert client.get("/v1/drains/count").json() == {"drains": 251, "confirmed": 251}


def test_one_cell_holds_only_its_own_drains(client):
    here = client.post("/v1/drains", data={"lat": 12.934, "lon": 77.584, "person": phone(1)}).json()
    cell = f"{math.floor(here['lat'] * 100)}_{math.floor(here['lon'] * 100)}"
    assert [d["id"] for d in client.get("/v1/drains", params={"cells": cell}).json()] == [here["id"]]
    assert client.get("/v1/drains", params={"cells": "0_0,-3390_15120"}).json() == []
    assert client.get("/v1/drains/" + here["id"]).json() == here
    assert client.get("/v1/drains/nope").status_code == 404


@pytest.mark.parametrize("cells", ["", "1", "a_b", "1_2;3_4", "1_2,", ",".join(f"1_{i}" for i in range(201))])
def test_bad_cells_are_refused(client, cells):
    assert client.get("/v1/drains", params={"cells": cells}).status_code == 422


def test_reviewed_drains_do_not_push_new_reports_out_of_the_review(tmp_path, monkeypatch):
    monkeypatch.setenv("DRYDAY_REVIEW_KEY", KEY["X-Review-Key"])
    client = fill(tmp_path, 300)
    new = report(client, 1).json()["id"]
    assert [item["id"] for item in client.get("/v1/review", headers=KEY).json()] == [new]


def test_three_phones_on_one_network_do_not_confirm(client):
    home = network(1)
    drain = report(client, 1, headers=home).json()["id"]
    for n in (2, 3, 4):
        after = client.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": True}, headers=home)
    assert (after.json()["people"], after.json()["trust"]) == (4, "reported")
    for n in (5, 6):  # two people from elsewhere
        after = client.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": True}, headers=network(n))
    assert after.json()["trust"] == "confirmed"


def test_too_many_reports_from_one_network_are_refused_and_others_still_get_through(client, monkeypatch):
    monkeypatch.setattr(drains, "POSTS_PER_HOUR", 2)
    assert [report(client, 1, lat=12 + n / 10).status_code for n in range(3)] == [200, 200, 429]
    assert report(client, 2).status_code == 200


def test_the_address_is_not_stored_and_its_code_goes_after_the_review(client, folder):
    drain = report(client, 1).json()["id"]
    assert b"203.0.113" not in (folder / "drains.db").read_bytes()

    def codes():
        with sqlite3.connect(folder / "drains.db") as db:
            return db.execute("SELECT network FROM sightings").fetchall()

    assert codes()[0][0]
    client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY)
    assert codes() == [(None,)]


def test_networks(tmp_path):
    store = drains.Store(tmp_path)
    assert store.network_name("2001:db8:1:2::5") == store.network_name("2001:db8:1:2:ffff::9")
    assert store.network_name("2001:db8:1:3::5") != store.network_name("2001:db8:1:2::5")
    assert drains.Store(tmp_path).network_name("203.0.113.1") == store.network_name("203.0.113.1")


def test_only_the_tunnel_can_name_another_address(folder):
    with TestClient(create_app(), client=("198.51.100.7", 50000)) as stranger:
        drain = report(stranger, 1).json()["id"]
        for n in (2, 3):  # pretends to be three networks
            last = stranger.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": True}, headers=network(n))
    assert last.json()["trust"] == "reported"


def test_a_file_from_before_the_network_rule_still_works(client, folder):
    folder.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(folder / "drains.db") as db:
        db.executescript("""
        CREATE TABLE drains (id TEXT PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL, side TEXT, heading REAL, review TEXT);
        CREATE TABLE sightings (drain_id TEXT NOT NULL REFERENCES drains(id), person TEXT NOT NULL,
            open INTEGER NOT NULL, at TEXT NOT NULL, photo TEXT, PRIMARY KEY (drain_id, person));
        INSERT INTO drains VALUES ('d-old', 12.93, 77.58, NULL, NULL, NULL);
        INSERT INTO sightings VALUES ('d-old', 'phone-0001', 1, '2026-12-25T10:00:00+00:00', NULL);
        """)
    for n in (2, 3):
        last = client.post("/v1/drains/d-old/seen", json={"person": phone(n), "open": True}, headers=network(n))
    assert (last.json()["people"], last.json()["trust"]) == (3, "confirmed")


def photos_in(folder):
    return len(list((folder / "photos").iterdir()))


def test_photos_go_when_they_are_replaced_or_the_drain_is_removed(client, folder):
    small = jpeg((64, 64))
    drain = report(client, 1, photo=small).json()["id"]
    report(client, 1, photo=small)  # sent again
    assert photos_in(folder) == 1
    report(client, 1)  # without a photo, the old one stays
    report(client, 2, photo=small, same_as=drain)
    assert photos_in(folder) == 2
    client.post(f"/v1/review/{drain}", json={"decision": "removed"}, headers=KEY)
    assert photos_in(folder) == 0


def test_confirming_keeps_the_photos_except_of_a_phone_that_said_covered(client, folder):
    small = jpeg((64, 64))
    drain = report(client, 1, photo=small).json()["id"]
    report(client, 2, photo=small, same_as=drain)
    client.post(f"/v1/drains/{drain}/seen", json={"person": phone(2), "open": False}, headers=network(2))
    client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY)
    assert photos_in(folder) == 1


def test_the_same_drain_can_not_be_far_away(client):
    drain = report(client, 1).json()["id"]
    assert report(client, 2, same_as=drain, lat=HERE["lat"] + 0.0002).json()["people"] == 2  # 22 m
    assert report(client, 3, same_as=drain, lat=40).status_code == 422
    assert client.get(f"/v1/drains/{drain}").json()["people"] == 2


def test_a_pothole_is_listed_as_one(client):
    assert report(client, 1, kind="pothole").json()["kind"] == "pothole"
    assert report(client, 1).json()["kind"] == "drain"  # same place and phone, but another thing
    assert sorted(d["kind"] for d in client.get("/v1/drains").json()) == ["drain", "pothole"]
    assert report(client, 1, kind="lake").status_code == 422


def test_reports_from_before_there_were_kinds_are_drains(client, folder):
    (folder).mkdir()
    with closing(sqlite3.connect(folder / "drains.db")) as db, db:
        db.execute("CREATE TABLE drains (id TEXT PRIMARY KEY, lat REAL NOT NULL, lon REAL NOT NULL, side TEXT, heading REAL, review TEXT)")
        db.execute("INSERT INTO drains VALUES ('d-old', 12.9, 77.5, NULL, NULL, 'confirmed')")
    [old] = client.get("/v1/drains").json()
    assert (old["id"], old["kind"], old["trust"]) == ("d-old", "drain", "confirmed")


@pytest.mark.parametrize("kind", ["underpass", "wire", "trench"])
def test_other_dangers_of_rain_can_be_reported(client, kind):
    assert report(client, 1, kind=kind).json()["kind"] == kind
