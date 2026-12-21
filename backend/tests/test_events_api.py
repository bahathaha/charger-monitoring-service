import pytest

from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient

from main import create_app

#Pytest fixtures
@pytest.fixture
def app():
    return create_app()


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def store(app):
    return app.state.event_store


def heartbeat_data():
    return {
        "event_id": "E1",
        "type": "heartbeat",
        "charger_id": "C1",
        "timestamp": "2026-11-02T06:00:00Z"
    }


def session_data(event_type="session_start"):
    return {
        "event_id": "E2",
        "type": event_type,
        "charger_id": "C1",
        "timestamp": "2026-11-02T06:00:00Z",
        "session_id": "S1",
        "meter_wh": 1000
    }

#Test valid heartbeat ingestion
def test_ingest_valid_heartbeat(client, store):
    response = client.post(
        "/events",
        json=heartbeat_data()
    )

    assert response.status_code == 200
    assert response.json() == {"status": "accepted"}

    assert store.count() == 1
    assert store.get_charger_ids() == ["C1"]

    event = store.get_event("E1")

    assert event is not None
    assert event.type == "heartbeat"
    assert event.charger_id == "C1"

#Test valid session events
@pytest.mark.parametrize("event_type", [
    "session_start",
    "meter_value",
    "session_stop"
])
def test_ingest_session_events(client, store, event_type):
    response = client.post(
        "/events",
        json=session_data(event_type)
    )

    assert response.status_code == 200
    assert response.json() == {"status": "accepted"}

    assert store.count() == 1

    events = store.get_session_events("S1")

    assert len(events) == 1
    assert events[0].type == event_type
    assert events[0].meter_wh == 1000

#Test duplicate event ingestion
def test_duplicate_event(client, store):
    data = heartbeat_data()

    first = client.post("/events", json=data)
    second = client.post("/events", json=data)

    assert first.status_code == 200
    assert first.json() == {"status": "accepted"}

    assert second.status_code == 200
    assert second.json() == {"status": "duplicate"}

    assert store.count() == 1
    assert len(store.get_charger_events("C1")) == 1

def test_duplicate_session_event(client, store):
    data = session_data()

    first = client.post("/events", json=data)
    second = client.post("/events", json=data)

    assert first.json() == {"status": "accepted"}
    assert second.json() == {"status": "duplicate"}

    assert store.count() == 1
    assert len(store.get_charger_events("C1")) == 1
    assert len(store.get_session_events("S1")) == 1

#Test unknown event types
def test_unknown_event_type(client, store):
    response = client.post(
        "/events",
        json={
            "type": "firmware_update",
            "charger_id": "C99"
        }
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}

    assert store.count() == 0
    assert store.get_charger_ids() == []

#Test missing required fields
@pytest.mark.parametrize("field", [
    "event_id",
    "type",
    "charger_id",
    "timestamp"
])
def test_missing_common_fields(client, store, field):
    data = heartbeat_data()
    del data[field]

    response = client.post("/events", json=data)

    assert response.status_code == 400

    assert response.json() == {
        "detail": f"Missing required field: {field}"
    }

    assert store.count() == 0
    assert store.get_charger_ids() == []

@pytest.mark.parametrize("field", [
    "session_id",
    "meter_wh"
])
def test_missing_session_fields(client, store, field):
    data = session_data()
    del data[field]

    response = client.post("/events", json=data)

    assert response.status_code == 400

    assert response.json() == {
        "detail": f"Missing required field: {field}"
    }

    assert store.count() == 0
    assert store.get_charger_ids() == []
    assert store.get_session_events("S1") == []

#Test incorrect data types
@pytest.mark.parametrize("field, value", [
    ("event_id", 123),
    ("type", 123),
    ("charger_id", None),
    ("timestamp", 123)
])
def test_invalid_common_field_types(
    client, store, field, value
):
    data = heartbeat_data()
    data[field] = value

    response = client.post("/events", json=data)

    assert response.status_code == 400
    assert store.count() == 0
    assert store.get_charger_ids() == []

@pytest.mark.parametrize("value", [
    "1000",
    1000.5,
    True,
    None
])
def test_invalid_meter_value(client, store, value):
    data = session_data()
    data["meter_wh"] = value

    response = client.post("/events", json=data)

    assert response.status_code == 400
    assert store.count() == 0
    assert store.get_session_events("S1") == []

#Test invalid timestamps
@pytest.mark.parametrize("timestamp", [
    "invalid-date",
    "2026-11-02T06:00:00",
    "2026-13-02T06:00:00Z"
])
def test_invalid_timestamp(client, store, timestamp):
    data = heartbeat_data()
    data["timestamp"] = timestamp

    response = client.post("/events", json=data)

    assert response.status_code == 400
    assert store.count() == 0
    assert store.get_charger_ids() == []

#Test invalid JSON
def test_invalid_json(client, store):
    response = client.post(
        "/events",
        content='{"type": "heartbeat",}',
        headers={
            "Content-Type": "application/json"
        }
    )

    assert response.status_code == 400

    assert response.json() == {
        "detail": "Invalid JSON body"
    }

    assert store.count() == 0

#Test non-object request bodies
@pytest.mark.parametrize("data", [
    [],
    "heartbeat",
    123,
    True
])
def test_non_object_request(client, store, data):
    response = client.post("/events", json=data)

    assert response.status_code == 400

    assert response.json() == {
        "detail": "Event must be a JSON object"
    }

    assert store.count() == 0


def test_null_request(client, store):
    response = client.post(
        "/events",
        content="null",
        headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 400

    assert response.json() == {
        "detail": "Event must be a JSON object"
    }

    assert store.count() == 0

#Test out-of-order session events
def test_out_of_order_session_events(client, store):
    events = [
        {
            "event_id": "E3",
            "type": "session_stop",
            "charger_id": "C1",
            "timestamp": "2026-11-02T07:00:00Z",
            "session_id": "S1",
            "meter_wh": 6000
        },
        {
            "event_id": "E2",
            "type": "meter_value",
            "charger_id": "C1",
            "timestamp": "2026-11-02T06:30:00Z",
            "session_id": "S1",
            "meter_wh": 3500
        },
        {
            "event_id": "E1",
            "type": "session_start",
            "charger_id": "C1",
            "timestamp": "2026-11-02T06:00:00Z",
            "session_id": "S1",
            "meter_wh": 1000
        }
    ]

    for event in events:
        response = client.post("/events", json=event)

        assert response.status_code == 200
        assert response.json() == {"status": "accepted"}

    assert store.count() == 3

    stored_events = store.get_session_events("S1")

    assert len(stored_events) == 3

    assert [
        event.event_id for event in stored_events
    ] == ["E3", "E2", "E1"]

    chronological_events = sorted(
        stored_events,
        key=lambda event: event.timestamp
    )

    assert [
        event.event_id for event in chronological_events
    ] == ["E1", "E2", "E3"]

#Test that rejected events do not modify existing state
def test_rejected_event_preserves_existing_state(
    client, store
):
    client.post("/events", json=heartbeat_data())

    data = session_data()
    data["charger_id"] = "C99"
    del data["meter_wh"]

    response = client.post("/events", json=data)

    assert response.status_code == 400

    assert store.count() == 1
    assert store.get_charger_ids() == ["C1"]

    assert store.get_event("E1") is not None
    assert store.get_event("E2") is None

    assert store.get_charger_events("C99") == []
    assert store.get_session_events("S1") == []

#Test timestamp normalization through the API
def test_timezone_normalization(client, store):
    data = heartbeat_data()
    data["timestamp"] = "2026-11-02T11:30:00+05:30"

    response = client.post("/events", json=data)

    assert response.status_code == 200

    event = store.get_event("E1")

    assert event.timestamp.isoformat() == (
        "2026-11-02T06:00:00+00:00"
    )

#Test concurrent duplicate HTTP requests
def test_concurrent_duplicate_requests(client, store):
    data = session_data()

    def send_event(_):
        response = client.post("/events", json=data)

        assert response.status_code == 200

        return response.json()["status"]

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(send_event, range(20))
        )

    assert results.count("accepted") == 1
    assert results.count("duplicate") == 19

    assert store.count() == 1

    assert len(store.get_charger_events("C1")) == 1
    assert len(store.get_session_events("S1")) == 1