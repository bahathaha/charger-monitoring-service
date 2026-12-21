import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def client():
    with TestClient(create_app(), follow_redirects=False) as api:
        yield api


def event(key, kind, time, wh, session="S1", charger="C1"):
    return dict(event_id=key, type=kind, timestamp=f"2026-01-01T{time}",
                session_id=session, charger_id=charger, meter_wh=wh)


START = event("a", "session_start", "10:00:00Z", 1000)
METER = event("b", "meter_value", "10:10:00Z", 1250)
STOP = event("c", "session_stop", "10:20:00Z", 1450)


def ingest(client, *rows):
    for row in rows:
        response = client.post("/events", json=row)
        assert response.status_code == 200
        assert response.json() == {"status": "accepted"}


def listing(client):
    response = client.get("/sessions")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"sessions"}
    for row in body["sessions"]:
        if row["status"] != "missing_start":
            assert type(row["energy_wh"]) is int
    return body["sessions"]


def test_empty_and_heartbeat_only_stores_have_no_sessions(client):
    assert listing(client) == []
    ingest(client, dict(event_id="h", type="heartbeat", charger_id="C1",
                        timestamp="2026-01-01T10:00:00Z"))
    assert listing(client) == []


def test_sorted_listing_matches_individual_energy_queries(client):
    ingest(client,
           event("d", "session_stop", "10:15:00Z", 700, "S2", "C2"),
           STOP, START,
           event("e", "session_start", "10:01:00Z", 2000, "S10"),
           event("f", "meter_value", "10:02:00Z", 2050, "S10"))
    rows = listing(client)
    assert rows == [
        dict(session_id="S1", charger_id="C1", status="completed", energy_wh=450),
        dict(session_id="S10", charger_id="C1", status="in_progress", energy_wh=50),
        dict(session_id="S2", charger_id="C2", status="missing_start", energy_wh=None),
    ]
    for row in rows:
        response = client.get(f"/sessions/{row['session_id']}/energy")
        if row["status"] == "missing_start":
            assert response.status_code == 409
            assert response.json() == {"error": "missing_start"}
        else:
            assert response.status_code == 200
            assert response.json() == row


@pytest.mark.parametrize("reading, status, wh", [
    (METER, "in_progress", 250),
    (STOP, "completed", 450),
])
def test_late_start_replaces_missing_energy(client, reading, status, wh):
    ingest(client, reading)
    assert listing(client) == [
        dict(session_id="S1", charger_id="C1", status="missing_start", energy_wh=None)
    ]
    ingest(client, START)
    assert listing(client) == [
        dict(session_id="S1", charger_id="C1", status=status, energy_wh=wh)
    ]


def test_latest_meter_by_instant_then_stop_priority(client):
    ingest(client, START)
    assert listing(client)[0]["energy_wh"] == 0
    ingest(client, event("d", "meter_value", "10:30:00.001Z", 1600),
           event("e", "meter_value", "16:00:00+05:30", 1700))
    assert listing(client)[0]["energy_wh"] == 600
    ingest(client, STOP)
    assert listing(client) == [
        dict(session_id="S1", charger_id="C1", status="completed", energy_wh=450)
    ]


def test_retries_and_historical_charger_queries_leave_sessions_unchanged(client):
    ingest(client, START, METER, STOP)
    before = listing(client)
    for row in (START, METER, STOP):
        retry = client.post("/events", json=row)
        assert retry.status_code == 200
        assert retry.json() == {"status": "duplicate"}
    historical = client.get("/chargers", params={"at": "2026-01-01T09:00:00Z"})
    assert historical.status_code == 200
    assert historical.json()["chargers"] == []
    assert listing(client) == before
    assert client.app.state.event_store.count() == 3


def test_session_listing_is_isolated_between_apps(client):
    ingest(client, START, STOP)
    with TestClient(create_app()) as other:
        assert listing(other) == []
        ingest(other, START, METER)
        assert listing(other)[0]["energy_wh"] == 250
    assert listing(client)[0]["energy_wh"] == 450
