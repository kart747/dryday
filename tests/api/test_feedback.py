import logging

import pytest


def test_feedback_is_logged(make_client, caplog):
    caplog.set_level(logging.INFO)
    response = make_client().post("/v1/feedback", json={"result_id": "r_8f2a", "kind": "looks_wrong"})
    assert (response.status_code, response.json()) == (200, {"ok": True})
    assert "r_8f2a" in caplog.text


@pytest.mark.parametrize(
    "body",
    [
        {"result_id": "r_8f2a", "kind": "looks_right"},
        {"kind": "looks_wrong"},
        {"result_id": "", "kind": "looks_wrong"},
        {"result_id": "r_1\nfake log line", "kind": "looks_wrong"},
        {"result_id": "r" * 100, "kind": "looks_wrong"},
    ],
)
def test_bad_feedback_is_rejected(make_client, body):
    assert make_client().post("/v1/feedback", json=body).status_code == 422
