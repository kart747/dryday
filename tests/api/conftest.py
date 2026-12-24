import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def make_client(monkeypatch, tmp_path):
    """Start the API on an empty maps folder, so real maps on this machine never matter."""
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
