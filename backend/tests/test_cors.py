import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("FRONTEND_PORT", raising=False)
    with TestClient(create_app()) as api:
        yield api


@pytest.mark.parametrize("origin", ["http://localhost:3000", "http://127.0.0.1:3000"])
@pytest.mark.parametrize("path", ["/chargers", "/sessions"])
def test_local_frontend_can_read_listings(client, origin, path):
    response = client.get(path, headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-credentials" not in response.headers
    assert "Origin" in response.headers["vary"]


@pytest.mark.parametrize("origin", [
    "http://localhost:3001",
    "https://localhost:3000",
    "http://example.test:3000",
])
def test_other_origins_receive_no_read_permission(client, origin):
    response = client.get("/chargers", headers={"Origin": origin})
    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("port, origin", [
    ("5173", "http://localhost:5173"),
    ("5173", "http://127.0.0.1:5173"),
    ("80", "http://localhost"),
])
def test_custom_frontend_port_replaces_default(monkeypatch, port, origin):
    monkeypatch.setenv("FRONTEND_PORT", port)
    with TestClient(create_app()) as api:
        response = api.get("/sessions", headers={"Origin": origin})
        assert response.headers["access-control-allow-origin"] == origin
        old = api.get("/sessions", headers={"Origin": "http://localhost:3000"})
        assert "access-control-allow-origin" not in old.headers


def test_get_preflight_allows_only_get(client):
    origin = "http://localhost:3000"
    response = client.options("/chargers", headers={
        "Origin": origin,
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["access-control-allow-methods"] == "GET"
    assert "access-control-allow-credentials" not in response.headers


def test_disallowed_origin_fails_preflight(client):
    response = client.options("/sessions", headers={
        "Origin": "http://example.test:3000",
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_json_post_preflight_fails_without_ingesting(client):
    response = client.options("/events", headers={
        "Origin": "http://localhost:3000",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert response.status_code == 400
    assert "POST" not in response.headers["access-control-allow-methods"]
    assert client.app.state.event_store.count() == 0


def test_direct_ingestion_without_origin_is_unchanged(client):
    response = client.post("/events", json={
        "event_id": "E1", "type": "heartbeat", "charger_id": "C1",
        "timestamp": "2026-01-01T10:00:00Z",
    })
    assert response.status_code == 200
    assert response.json() == {"status": "accepted"}
    assert "access-control-allow-origin" not in response.headers
    assert client.app.state.event_store.count() == 1


def test_frontend_can_read_validation_errors(client):
    origin = "http://localhost:3000"
    response = client.get("/chargers?at=bad", headers={"Origin": origin})
    assert response.status_code == 400
    assert response.headers["access-control-allow-origin"] == origin
