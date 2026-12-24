"""The route with a fake pipeline, on SYNTHETIC maps and pictures. Real models: the gpu test."""

import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest
from PIL import Image

from core.types import MESSAGE_NO_DRAIN, MESSAGE_REFUSED, LocalizeResult, Quality

MAP = {"id": "synthetic", "version": 1, "captured_on": "2026-12-25"}


def photo_file(size=(80, 60), focal_35mm=26, orientation=6):
    exif = Image.Exif()
    exif[0x0112] = orientation
    exif.get_ifd(0x8769)[0xA405] = focal_35mm
    file = io.BytesIO()
    noise = np.random.default_rng(1).integers(0, 256, (size[1], size[0], 3), np.uint8)
    Image.fromarray(noise).save(file, "JPEG", exif=exif)
    return file.getvalue()


def post(client, data=None, map_id="synthetic"):
    files = {"photo": ("x.jpg", photo_file() if data is None else data, "image/jpeg")}
    return client.post("/v1/localize", files=files, data={"map_id": map_id})


def located(bundle, **changes):
    fields = {"status": "located", "result_id": "r_1", "map": bundle.info, "message": MESSAGE_NO_DRAIN}
    return LocalizeResult(**fields | changes)


@pytest.fixture
def pipeline(monkeypatch):
    """Replaces the real pipeline with `fake(image, bundle, focal_px)`."""

    def use(fake):
        monkeypatch.setattr("locate.pipeline.localize", fake)

    return use


def assert_refused(response, reason):
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["reason"], body["message"]) == ("refused", reason, MESSAGE_REFUSED)
    assert body["map"] == MAP and body["hazards"] == [] and body["result_id"]


def test_the_pipeline_gets_the_upright_photo_its_map_and_the_focal_length(
    make_client, add_map, pipeline
):
    calls = []

    def fake(image, bundle, focal_px):
        calls.append((image.shape, bundle.info.id, len(bundle.hazards), focal_px))
        return located(bundle)

    pipeline(fake)
    add_map("other")
    add_map("synthetic", lat=1.0, lon=2.0)
    response = post(make_client())
    assert calls == [((80, 60, 3), "synthetic", 1, pytest.approx(60.09, abs=0.01))]
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["message"], body["map"]) == ("located", MESSAGE_NO_DRAIN, MAP)


def test_numbers_json_cannot_hold_do_not_break_a_refusal(make_client, add_map, pipeline):
    quality = Quality(inliers=5, uncertainty_m=float("inf"), camera_height_m=float("nan"))
    pipeline(
        lambda image, bundle, focal_px: located(
            bundle, status="refused", reason="too_few_inliers", message=MESSAGE_REFUSED, quality=quality
        )
    )
    add_map("synthetic")
    response = post(make_client())
    assert_refused(response, "too_few_inliers")
    assert response.json()["quality"]["inliers"] == 5


@pytest.mark.parametrize("data", [b"not a photo", photo_file()[:-500]])
def test_an_unreadable_photo_is_refused_before_the_pipeline(make_client, add_map, pipeline, data):
    pipeline(lambda *args, **options: pytest.fail("the pipeline ran"))
    add_map("synthetic")
    assert_refused(post(make_client(), data), "unreadable_photo")


def test_a_broken_pipeline_is_a_logged_refusal(make_client, add_map, pipeline, caplog):
    calls = []

    def broken(image, bundle, **options):
        calls.append(options)
        raise RuntimeError("out of memory")

    pipeline(broken)
    add_map("synthetic")
    assert_refused(post(make_client()), "not_ready")
    assert "out of memory" in caplog.text
    assert len(calls) == 1 and "use_mask" not in calls[0]


def test_two_photos_at_once_take_turns(make_client, add_map, pipeline):
    running, most = 0, 0
    count = threading.Lock()

    def slow(image, bundle, focal_px):
        nonlocal running, most
        with count:
            running += 1
            most = max(most, running)
        time.sleep(0.05)
        with count:
            running -= 1
        return located(bundle)

    pipeline(slow)
    add_map("synthetic")
    client = make_client()
    with ThreadPoolExecutor(4) as pool:
        answers = list(pool.map(lambda _: post(client).json()["status"], range(4)))
    assert answers == ["located"] * 4
    assert most == 1


def test_healthz_says_when_the_models_are_loaded(make_client, add_map):
    add_map("synthetic")
    assert make_client().get("/healthz").json() == {"models_loaded": True, "maps_loaded": 1}


def test_models_that_do_not_load_refuse_every_photo(
    make_client, add_map, pipeline, monkeypatch, caplog
):
    def broken():
        raise OSError("no download")

    add_map("synthetic")
    monkeypatch.setattr("api.locating.load_models", broken)
    pipeline(lambda *args, **options: pytest.fail("the pipeline ran"))
    client = make_client()
    assert client.get("/healthz").json() == {"models_loaded": False, "maps_loaded": 1}
    assert_refused(post(client), "not_ready")
    assert "no download" in caplog.text


@pytest.mark.parametrize("env", [{}, {"DRYDAY_STUB": "1"}])
def test_no_models_are_loaded_without_a_real_map(make_client, monkeypatch, env):
    monkeypatch.setattr("api.locating.load_models", lambda: pytest.fail("loaded"))
    assert make_client(**env).get("/healthz").json()["models_loaded"] is False
