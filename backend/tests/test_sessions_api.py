import pytest
from fastapi.testclient import TestClient

from main import create_app


@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


def event(event_id, kind, time, wh, session="S1", charger="C1"):
    return {
        "event_id": event_id,
        "type": kind,
        "timestamp": f"2026-01-01T{time}",
        "meter_wh": wh,
        "session_id": session,
        "charger_id": charger,
    }


START = event("start", "session_start", "10:00:00Z", 1000)
METER = event("meter", "meter_value", "10:10:00Z", 1250)
STOP = event("stop", "session_stop", "10:20:00Z", 1450)


def ingest(client, *events):
    for payload in events:
        response = client.post("/events", json=payload)
        assert response.status_code == 200
        assert response.json() == {"status": "accepted"}


def assert_energy(client, status, wh, session="S1", charger="C1"):
    response = client.get(f"/sessions/{session}/energy")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "session_id": session,
        "charger_id": charger,
        "status": status,
        "energy_wh": wh,
    }
    assert type(body["energy_wh"]) is int


def assert_error(client, code, error, session="S1"):
    response = client.get(f"/sessions/{session}/energy")
    assert response.status_code == code
    assert response.json() == {"error": error}


def test_unknown_session(client):
    assert_error(client, 404, "unknown_session")


@pytest.mark.parametrize("events", [(METER,), (STOP,), (STOP, METER)])
def test_missing_start(client, events):
    ingest(client, *events)
    assert_error(client, 409, "missing_start")


def test_session_progression(client):
    ingest(client, START)
    assert_energy(client, "in_progress", 0)
    ingest(client, METER)
    assert_energy(client, "in_progress", 250)
    ingest(client, STOP)
    assert_energy(client, "completed", 450)


@pytest.mark.parametrize("reading, status, wh", [
    (METER, "in_progress", 250),
    (STOP, "completed", 450),
])
def test_late_start_recovers_session(client, reading, status, wh):
    ingest(client, reading)
    assert_error(client, 409, "missing_start")
    ingest(client, START)
    assert_energy(client, status, wh)


@pytest.mark.parametrize("older, newer", [
    ("10:05:00Z", "10:15:00Z"),
    ("15:35:00+05:30", "06:15:00-04:00"),
    ("10:05:00.000001Z", "10:05:00.000002Z"),
])
def test_latest_meter_by_instant(client, older, newer):
    ingest(
        client, START,
        event("a", "meter_value", newer, 1300),
        event("z", "meter_value", older, 1400),
    )
    assert_energy(client, "in_progress", 300)


@pytest.mark.parametrize("stop_first", [True, False])
def test_stop_overrides_newer_meter_in_either_order(client, stop_first):
    newer = event("new", "meter_value", "10:30:00Z", 1600)
    ingest(client, START, STOP if stop_first else newer)
    if stop_first:
        assert_energy(client, "completed", 450)
    else:
        assert_energy(client, "in_progress", 600)
    ingest(client, newer if stop_first else STOP)
    assert_energy(client, "completed", 450)


@pytest.mark.parametrize("retry", [START, METER, STOP], ids=["start", "meter", "stop"])
def test_duplicate_retry_preserves_answer(client, app, retry):
    ingest(client, START, METER, STOP)
    assert_energy(client, "completed", 450)
    response = client.post("/events", json=retry)
    assert response.status_code == 200
    assert response.json() == {"status": "duplicate"}
    assert app.state.event_store.count() == 3
    assert_energy(client, "completed", 450)


@pytest.mark.parametrize("kind, status", [
    ("meter_value", "in_progress"),
    ("session_stop", "completed"),
])
@pytest.mark.parametrize("reading, wh", [(1000, 0), (925, -75)])
def test_zero_and_negative_differences(client, kind, status, reading, wh):
    ingest(client, START, event("reading", kind, "10:15:00Z", reading))
    assert_energy(client, status, wh)


@pytest.mark.parametrize("reverse", [False, True])
def test_equal_instants_use_lexical_event_ids(client, reverse):
    readings = [
        event("E10", "meter_value", "10:10:00Z", 1100),
        event("E2", "meter_value", "11:10:00+01:00", 1300),
    ]
    if reverse:
        readings.reverse()
    ingest(client, START, *readings)
    assert_energy(client, "in_progress", 300)


def test_earliest_start_charger_and_latest_stop(client):
    ingest(
        client,
        event("later", "session_start", "10:05:00Z", 1100, charger="C2"),
        event("last", "session_stop", "10:30:00Z", 1700, charger="C3"),
        START, STOP,
    )
    assert_energy(client, "completed", 700, charger="C1")


def test_sessions_are_isolated_across_and_within_chargers(client):
    ingest(
        client, START,
        event("s2", "session_start", "10:02:00Z", 3000, session="S2"),
        event("s3", "session_stop", "10:03:00Z", 900, session="S3", charger="C2"),
        METER,
        event("end2", "session_stop", "10:15:00Z", 3080, session="S2"),
    )
    assert_energy(client, "in_progress", 250)
    assert_energy(client, "completed", 80, session="S2")
    assert_error(client, 409, "missing_start", session="S3")
    assert_error(client, 404, "unknown_session", session="S4")


def test_app_instances_have_independent_stores(client):
    ingest(client, START, STOP)
    with TestClient(create_app()) as other:
        assert_error(other, 404, "unknown_session")
        ingest(other, START, METER)
        assert_energy(other, "in_progress", 250)
    assert_energy(client, "completed", 450)


def test_queries_preserve_store_and_arrival_order(client, app):
    ingest(client, STOP, START, METER)
    store = app.state.event_store
    before = store.get_session_events("S1")
    assert [item.event_id for item in before] == ["stop", "start", "meter"]
    for _ in range(2):
        assert_energy(client, "completed", 450)
        assert_error(client, 404, "unknown_session", session="unknown")
    assert store.count() == 3
    assert store.get_session_events("S1") == before
    assert store.get_charger_events_snapshot() == {"C1": before}
