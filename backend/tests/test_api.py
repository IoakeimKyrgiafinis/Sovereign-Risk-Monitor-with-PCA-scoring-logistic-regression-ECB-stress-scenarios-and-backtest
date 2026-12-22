from fastapi.testclient import TestClient

import main
from tests.synthetic import synthetic_panel


def test_api_serves_the_same_payloads(monkeypatch):
    monkeypatch.setattr(main, "load_panel", synthetic_panel)
    with TestClient(main.app) as client:
        assert client.get("/").json()["models_ready"] is True
        assert len(client.get("/api/scores/").json()["data"]) == 10
        assert "probability" in client.get("/api/macro/metrics").json()["data"]
        assert client.get("/api/stress/adverse").json()["scenario"] == "adverse"
        assert client.get("/api/stress/nope").status_code == 404
        assert "scoring" in client.get("/api/meta").json()
