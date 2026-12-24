import json
import re
from pathlib import Path

import pytest

CONTRACT = (Path(__file__).parents[2] / "CONTRACT.md").read_text(encoding="utf-8")
REFUSED = "Can't locate this street. Don't walk through the water."


def contract_example():
    blocks = re.findall(r"```json\n(.*?)```", CONTRACT, re.DOTALL)
    return next(b for b in map(json.loads, blocks) if b.get("status") == "located")


def post(client, map_id="lane01"):
    return client.post(
        "/v1/localize", files={"photo": ("x.jpg", b"synthetic", "image/jpeg")}, data={"map_id": map_id}
    )


def test_stub_returns_the_contract_example(make_client):
    response = post(make_client(DRYDAY_STUB="1"))
    assert response.status_code == 200
    assert response.json() == contract_example()


def test_stub_refuses_a_street_it_does_not_have(make_client):
    response = post(make_client(DRYDAY_STUB="1"), map_id="elsewhere")
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["reason"], body["message"]) == ("refused", "unknown_map", REFUSED)
    assert "hazards" not in body or body["hazards"] == []


def test_stub_lists_the_example_map(make_client):
    client = make_client(DRYDAY_STUB="1")
    maps = client.get("/v1/maps").json()
    assert [m["id"] for m in maps] == ["lane01"]
    assert client.get("/v1/maps/near", params={"lat": 1, "lon": 2}).json() == maps[0]
    assert client.get("/healthz").json() == {"models_loaded": False, "maps_loaded": 1}


@pytest.mark.parametrize("stub", ["0", "", "true"])
def test_without_the_stub_nothing_is_ever_located(make_client, stub):
    response = post(make_client(DRYDAY_STUB=stub))
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["message"]) == ("refused", REFUSED)
    assert body["result_id"]


def test_localize_needs_a_photo_and_a_map(make_client):
    client = make_client(DRYDAY_STUB="1")
    assert client.post("/v1/localize", data={"map_id": "lane01"}).status_code == 422
    assert client.post("/v1/localize", files={"photo": b"x"}).status_code == 422


def test_a_real_map_is_refused_until_the_pipeline_exists(make_client, add_map):
    add_map("synthetic")
    response = post(make_client(), map_id="synthetic")
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["reason"], body["message"]) == ("refused", "not_ready", REFUSED)
    assert body["map"] == {"id": "synthetic", "version": 1, "captured_on": "2026-12-25"}


def test_errors_do_not_send_the_input_back(make_client):
    response = make_client().post("/v1/localize", data={"map_id": "x", "photo": "private"})
    assert response.status_code == 422
    assert "private" not in response.text
