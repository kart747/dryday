"""Pictures from a video, added to a report. Made-up pictures only."""

import io
import sqlite3
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import drains, videos
from api.main import create_app
from mapping.capture import list_photos, read_info

KEY = {"X-Review-Key": "test-key"}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("DRYDAY_STUB", "1")
    monkeypatch.setenv("DRYDAY_REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("DRYDAY_REVIEW_KEY", "test-key")
    return tmp_path / "reports"


@pytest.fixture
def client(folder):
    with TestClient(create_app(), client=("127.0.0.1", 50000)) as client:
        yield client


@pytest.fixture
def drain(client):
    return client.post("/v1/drains", data={"lat": 12.93, "lon": 77.58, "person": "phone-0001"}).json()["id"]


def picture():
    exif = Image.Exif()
    exif[0x010F] = "SecretPhoneMaker"
    out = io.BytesIO()
    Image.new("RGB", (64, 48), "gray").save(out, "JPEG", exif=exif)
    return out.getvalue()


def send(client, drain, count=12, person="phone-0001", names=None, headers=None, **more):
    names = names or [f"video-{i / 2:07.2f}s.jpg" for i in range(count)]
    return client.post(
        f"/v1/drains/{drain}/video",
        data={"person": person, "filmed_on": "2026-12-26", **more},
        files=[("pictures", (name, picture(), "image/jpeg")) for name in names],
        headers=headers,
    )


def folders(folder):
    return sorted((folder / "videos").iterdir()) if (folder / "videos").exists() else []


def test_the_folder_is_ready_for_the_map_tools(client, folder, drain):
    assert send(client, drain).json() == {"pictures": 12}
    [made] = folders(folder)
    photos = list_photos(made)
    assert len(photos) == 12 and photos[1].name == "video-0000.50s.jpg"
    info = read_info(photos[0])
    assert (info.taken_on, info.size) == ("2026-12-26", (64, 48))
    assert b"SecretPhoneMaker" not in photos[0].read_bytes()


def test_only_a_reviewer_sees_it(client, drain):
    send(client, drain, note="The board is 39 cm wide")
    assert "video" not in client.get("/v1/drains").text
    [item] = client.get("/v1/review", headers=KEY).json()
    [video] = item["videos"]
    assert (video["pictures"], video["filmed_on"], video["note"]) == (12, "2026-12-26", "The board is 39 cm wide")
    path = f"/v1/review/videos/{video['id']}/6"
    assert client.get(path).status_code == 403
    assert client.get(path, headers=KEY).headers["content-type"] == "image/jpeg"
    assert client.get(f"/v1/review/videos/{video['id']}/12", headers=KEY).status_code == 404
    assert client.get("/v1/review/videos/..%2F..%2Fdrains.db/0", headers=KEY).status_code == 404


def test_a_newer_one_from_the_same_phone_replaces_the_old_one(client, folder, drain):
    send(client, drain, 12)
    send(client, drain, 14)
    send(client, drain, 10, person="phone-0002")
    assert sorted(len(list_photos(made)) for made in folders(folder)) == [10, 14]


def test_removing_the_drain_deletes_it_and_confirming_keeps_it(client, folder, drain):
    send(client, drain)
    client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY)
    assert len(folders(folder)) == 1
    client.post(f"/v1/review/{drain}", json={"decision": "removed"}, headers=KEY)
    assert folders(folder) == []
    assert send(client, drain).status_code == 404


@pytest.mark.parametrize("names", [["../../x.jpg"] * 12, ["a.jpg"] * 12, ["video-0001.00s.jpg"] * 12])
def test_bad_or_double_names_are_refused(client, folder, drain, names):
    assert send(client, drain, names=names).status_code == 422
    assert folders(folder) == []


def test_too_few_or_too_many_pictures(client, folder, drain):
    assert send(client, drain, videos.MIN_PICTURES - 1).status_code == 422
    assert send(client, drain, videos.MAX_PICTURES + 1).status_code == 422
    assert folders(folder) == []


def test_a_broken_picture_leaves_nothing_behind(client, folder, drain):
    files = [("pictures", (f"video-{i:07.2f}s.jpg", b"broken" if i == 9 else picture())) for i in range(12)]
    answer = client.post(f"/v1/drains/{drain}/video", data={"person": "phone-0001", "filmed_on": "2026-12-26"}, files=files)
    assert answer.status_code == 422
    assert folders(folder) == []


def test_a_day_in_the_future_or_no_day_is_refused(client, drain):
    assert send(client, drain, filmed_on="2999-01-01").status_code == 422
    assert send(client, drain, filmed_on="yesterday").status_code == 422


def test_videos_use_up_the_hourly_limit_faster(client, drain):
    answers = [send(client, drain).status_code for _ in range(6)]
    assert answers[0] == 200 and answers[-1] == 429


def test_a_confirmed_drain_stays_in_the_review_until_its_video_is_used(client, folder, drain):
    send(client, drain)
    client.post(f"/v1/review/{drain}", json={"decision": "confirmed"}, headers=KEY)
    [item] = client.get("/v1/review", headers=KEY).json()
    path = f"/v1/review/videos/{item['videos'][0]['id']}/delete"
    assert client.post(path).status_code == 403
    assert client.post(path, headers=KEY).status_code == 200
    assert client.get("/v1/review", headers=KEY).json() == []
    assert folders(folder) == []
    assert client.post(path, headers=KEY).status_code == 404


def test_a_drain_removed_while_the_pictures_are_cleaned_leaves_none(client, folder, drain, monkeypatch):
    clean = drains.clean_photo

    def slow(data):
        client.post(f"/v1/review/{drain}", json={"decision": "removed"}, headers=KEY)
        return clean(data)

    monkeypatch.setattr(drains, "clean_photo", slow)
    assert send(client, drain).status_code == 404
    assert folders(folder) == []


def test_a_database_error_leaves_no_pictures(folder, tmp_path):
    store = drains.Store(folder)
    drain = store.add(12.9, 77.5, None, None, "drain")
    with closing(store._open()) as db, db:
        db.execute("DROP TABLE videos")
        db.execute("CREATE TABLE videos (id TEXT)")  # the insert has too many values
    with pytest.raises(sqlite3.Error):
        store.add_video(drain, "phone-0001", {"video-0000.00s.jpg": picture()}, date(2026, 12, 26), None)
    assert folders(folder) == []
