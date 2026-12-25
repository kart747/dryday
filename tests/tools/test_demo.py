import mimetypes
import subprocess

import pytest
from fastapi.testclient import TestClient

from tools import demo


@pytest.fixture
def web(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<title>DryDay</title>")
    (tmp_path / "assets" / "app.js").write_text("1")
    return tmp_path


def test_one_address_serves_the_app_and_the_api(web, monkeypatch):
    monkeypatch.setenv("DRYDAY_STUB", "1")
    with TestClient(demo.demo_app(web)) as client:
        assert "DryDay" in client.get("/").text
        assert client.get("/healthz").json()["maps_loaded"] == 1
        assert client.get("/v1/maps").json()[0]["id"] == "lane01"
        answer = client.post("/v1/localize", files={"photo": b"synthetic"}, data={"map_id": "lane01"})
        assert answer.json()["status"] == "located"


def test_sample_photos_come_from_their_own_folder(web, tmp_path, monkeypatch):
    monkeypatch.setenv("DRYDAY_STUB", "1")
    with TestClient(demo.demo_app(web)) as client:
        assert client.get("/samples/samples.json").status_code == 404
    folder = tmp_path / "samples_elsewhere"
    folder.mkdir()
    (folder / "samples.json").write_text("[]")
    monkeypatch.setenv("DRYDAY_SAMPLES_DIR", str(folder))
    with TestClient(demo.demo_app(web)) as client:
        assert client.get("/samples/samples.json").json() == []


def test_scripts_run_even_if_the_computer_calls_them_plain_text(web, monkeypatch):
    # Some Windows registries do this, and then the browser shows a blank page.
    monkeypatch.setenv("DRYDAY_STUB", "1")
    monkeypatch.setitem(mimetypes.types_map, ".js", "text/plain")
    with TestClient(demo.demo_app(web)) as client:
        assert client.get("/assets/app.js").headers["content-type"].startswith("text/javascript")


def test_finds_the_tunnel_address():
    line = "2026-12-24T20:11:40Z INF |  https://until-asks-proudly.trycloudflare.com      |"
    assert demo.tunnel_url(line) == "https://until-asks-proudly.trycloudflare.com"


def test_an_error_about_the_tunnel_service_is_not_an_address():
    assert demo.tunnel_url('ERR Post "https://api.trycloudflare.com/tunnel": timeout') is None


@pytest.mark.parametrize(
    "stub, health, words",
    [
        (True, {"models_loaded": False, "maps_loaded": 1}, "made-up"),
        (False, {"models_loaded": False, "maps_loaded": 0}, "No map"),
        (False, {"models_loaded": False, "maps_loaded": 1}, "every photo will be refused"),
        (False, {"models_loaded": True, "maps_loaded": 2}, "Ready"),
    ],
)
def test_says_what_the_answers_are_worth(stub, health, words):
    assert words in demo.describe(stub, health)


def test_the_built_app_calls_the_address_it_was_opened_from(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(demo, "WEB", tmp_path)
    monkeypatch.setattr(demo, "need", lambda program: f"/bin/{program}")
    monkeypatch.setattr(subprocess, "run", lambda command, **options: calls.append((command, options)))
    monkeypatch.setenv("VITE_API_URL", "http://localhost:8000")
    demo.build_web()
    assert [command[1] for command, _ in calls] == ["ci", "run"]  # nothing installed yet
    assert calls[-1][1]["env"]["VITE_API_URL"] == "/"
    assert all(options["check"] for _, options in calls)


def test_only_the_copy_for_judges_is_built_without_a_server(monkeypatch, tmp_path):
    (tmp_path / "node_modules").mkdir()
    built = []
    monkeypatch.setattr(demo, "WEB", tmp_path)
    monkeypatch.setattr(demo, "need", lambda program: program)
    monkeypatch.setattr(subprocess, "run", lambda _, env, **__: built.append(env["VITE_NO_SERVER"]))
    monkeypatch.setenv("VITE_NO_SERVER", "1")
    demo.build_web()
    monkeypatch.setattr("sys.argv", ["demo", "--build"])
    demo.main()
    assert built == ["", "1"]


def test_a_missing_program_is_named(monkeypatch):
    monkeypatch.setattr(demo.shutil, "which", lambda program: None)
    with pytest.raises(SystemExit, match="cloudflared"):
        demo.need("cloudflared")
