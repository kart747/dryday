import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image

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
    with TestClient(create_app()) as client:
        yield client


def phone(n):
    return f"phone-{n:04d}"


def jpeg(size=(3000, 2000)):
    exif = Image.Exif()
    exif[0x010F] = "SecretPhoneMaker"
    exif.get_ifd(0x8825)[1] = "N"
    out = io.BytesIO()
    Image.new("RGB", size, "gray").save(out, "JPEG", exif=exif, comment=b"SecretComment")
    return out.getvalue()


def report(client, n=1, photo=None, **more):
    files = {"photo": ("a.jpg", photo, "image/jpeg")} if photo else None
    return client.post("/v1/drains", data={**HERE, "person": phone(n), **more}, files=files)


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
    last = client.post(f"/v1/drains/{drain}/seen", json={"person": phone(3), "open": True}).json()
    assert (last["people"], last["trust"]) == (3, "confirmed")
    assert len(client.get("/v1/drains").json()) == 1


def test_covered_votes_never_remove_a_warning(client):
    drain = report(client, 1).json()["id"]
    client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY)
    for n in range(2, 9):
        client.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": False})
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
        client.post(f"/v1/drains/{drain}/seen", json={"person": phone(n), "open": True})
    after = client.post(f"/v1/drains/{drain}/seen", json={"person": phone(3), "open": False}).json()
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
