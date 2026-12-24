import io
import tempfile

import pytest

from api.main import MAX_UPLOAD_BYTES

WEB = "http://localhost:5173"


def send(client, size, headers=None):
    return client.post(
        "/v1/localize",
        files={"photo": ("x.jpg", io.BytesIO(bytes(size)), "image/jpeg")},
        data={"map_id": "lane01"},
        headers=headers,
    )


def test_a_phone_photo_never_touches_the_disk(make_client, monkeypatch):
    def fail(self):
        raise AssertionError("photo written to disk")

    client = make_client(DRYDAY_STUB="1")
    monkeypatch.setattr(tempfile.SpooledTemporaryFile, "rollover", fail)
    assert send(client, 12_000_000).status_code == 200


def test_too_big_an_upload_is_refused_and_the_web_app_can_read_why(make_client):
    response = send(make_client(DRYDAY_STUB="1"), MAX_UPLOAD_BYTES + 1, {"Origin": WEB})
    assert response.status_code == 413
    assert response.headers["access-control-allow-origin"] == WEB


def test_an_upload_must_say_its_size(make_client):
    response = make_client().post(
        "/v1/localize", content=iter([b"x"]), headers={"Content-Type": "multipart/form-data; boundary=b"}
    )
    assert response.status_code == 411


def preflight(client, origin):
    return client.options(
        "/v1/feedback",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def test_cors_default_is_the_dev_web_app(make_client):
    client = make_client()
    assert preflight(client, WEB).headers["access-control-allow-origin"] == WEB
    assert "access-control-allow-origin" not in preflight(client, "https://evil.example").headers


@pytest.mark.parametrize("origin", ["https://a.example", "https://b.example"])
def test_cors_origins_come_from_the_environment(make_client, origin):
    client = make_client(DRYDAY_CORS_ORIGINS="https://a.example, https://b.example/")
    assert preflight(client, origin).headers["access-control-allow-origin"] == origin
