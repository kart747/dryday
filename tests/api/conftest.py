import json

import h5py
import pytest
from fastapi.testclient import TestClient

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


@pytest.fixture
def make_client(monkeypatch, tmp_path):
    """Start the API on an empty maps folder, so real maps on this machine never matter.

    No models are loaded. Tests that need an answer replace `locate.pipeline.localize`.
    """
    monkeypatch.setattr("api.locating.load_models", lambda: None)
    clients = []

    def start(**env):
        for name in ("DRYDAY_STUB", "DRYDAY_CORS_ORIGINS"):
            monkeypatch.delenv(name, raising=False)
        monkeypatch.setenv("DRYDAY_MAPS_DIR", str(tmp_path / "maps"))
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        from api.main import create_app

        client = TestClient(create_app())
        client.__enter__()  # runs startup, which loads the maps
        clients.append(client)
        return client

    yield start
    for client in clients:
        client.__exit__(None, None, None)
