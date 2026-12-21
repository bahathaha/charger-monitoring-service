import pytest
from fastapi.testclient import TestClient

from main import create_app


QUERY_TIME = "2026-11-02T08:30:00Z"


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


def ingest_heartbeat(
    client,
    event_id="E1",
    charger_id="C1",
    timestamp="2026-11-02T08:28:00Z"
):
    return client.post(
        "/events",
        json={
            "event_id": event_id,
            "type": "heartbeat",
            "charger_id": charger_id,
            "timestamp": timestamp
        }
    )


def ingest_session_event(
    client,
    event_id="E1",
    charger_id="C1",
    timestamp="2026-11-02T08:28:00Z",
    event_type="session_start"
):
    return client.post(
        "/events",
        json={
            "event_id": event_id,
            "type": event_type,
            "charger_id": charger_id,
            "timestamp": timestamp,
            "session_id": "S1",
            "meter_wh": 1000
        }
    )


def query_offline(client, at=QUERY_TIME):
    return client.get(
        "/chargers/offline",
        params={"at": at}
    )

def test_empty_store(client):
    response = query_offline(client)

    assert response.status_code == 200

    assert response.json() == {
        "at": QUERY_TIME,
        "offline": []
    }

def test_online_charger(client):
    ingestion = ingest_heartbeat(client)

    assert ingestion.status_code == 200

    response = query_offline(client)

    assert response.status_code == 200

    assert response.json() == {
        "at": QUERY_TIME,
        "offline": []
    }

def test_offline_charger(client):
    ingestion = ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:20:00Z"
    )

    assert ingestion.status_code == 200

    response = query_offline(client)

    assert response.status_code == 200

    assert response.json() == {
        "at": QUERY_TIME,
        "offline": ["C1"]
    }

def test_multiple_chargers_sorted(client):
    assert ingest_heartbeat(
        client, "E1", "C3",
        "2026-11-02T08:20:00Z"
    ).status_code == 200

    assert ingest_heartbeat(
        client, "E2", "C1",
        "2026-11-02T08:28:00Z"
    ).status_code == 200

    assert ingest_heartbeat(
        client, "E3", "C2",
        "2026-11-02T08:10:00Z"
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200

    assert response.json() == {
        "at": QUERY_TIME,
        "offline": ["C2", "C3"]
    }

def test_missing_at_parameter(client):
    response = client.get("/chargers/offline")

    assert response.status_code == 400

    assert response.json() == {
        "detail": "Missing required query parameter: at"
    }

@pytest.mark.parametrize(
    "timestamp",
    [
        "",
        "invalid",
        "12345",
        "2026-11-02",
        "2026-11-02T08:30:00",
        "2026-13-02T08:30:00Z",
        "2026-02-30T08:30:00Z",
        "2026-11-02T25:30:00Z",
        "2026-11-02T08:30:00+99:00"
    ]
)
def test_invalid_at_parameter(client, timestamp):
    response = query_offline(client, timestamp)

    assert response.status_code == 400

    assert "detail" in response.json()

@pytest.mark.parametrize(
    "timestamp",
    [
        "0001-01-01T00:00:00+01:00",
        "9999-12-31T23:59:59-01:00"
    ]
)
def test_timestamp_overflow(client, timestamp):
    response = query_offline(client, timestamp)

    assert response.status_code == 400

@pytest.mark.parametrize(
    "timestamp",
    [
        "2026-11-02T08:30:00Z",
        "2026-11-02T08:30:00+00:00",
        "2026-11-02T14:00:00+05:30",
        "2026-11-02T03:30:00-05:00"
    ]
)
def test_timezone_normalization(client, timestamp):
    assert ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:20:00Z"
    ).status_code == 200

    response = query_offline(client, timestamp)

    assert response.status_code == 200

    assert response.json() == {
        "at": QUERY_TIME,
        "offline": ["C1"]
    }

@pytest.mark.parametrize(
    "heartbeat_timestamp, expected_offline",
    [
        ("2026-11-02T08:30:00Z", []),
        ("2026-11-02T08:25:01Z", []),
        ("2026-11-02T08:25:00.001Z", []),
        ("2026-11-02T08:25:00Z", []),
        ("2026-11-02T08:24:59.999Z", ["C1"]),
        ("2026-11-02T08:24:59Z", ["C1"])
    ]
)
def test_heartbeat_timeout_boundary(
    client,
    heartbeat_timestamp,
    expected_offline
):
    assert ingest_heartbeat(
        client,
        timestamp=heartbeat_timestamp
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200

    assert response.json() == {
        "at": QUERY_TIME,
        "offline": expected_offline
    }

def test_fractional_query_timestamp(client):
    assert ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:25:00Z"
    ).status_code == 200

    response = query_offline(
        client,
        "2026-11-02T08:30:00.001Z"
    )

    assert response.status_code == 200

    assert response.json() == {
        "at": "2026-11-02T08:30:00.001000Z",
        "offline": ["C1"]
    }

@pytest.mark.parametrize(
    "event_type",
    [
        "session_start",
        "meter_value",
        "session_stop"
    ]
)
def test_session_only_charger(client, event_type):
    ingestion = ingest_session_event(
        client,
        event_type=event_type
    )

    assert ingestion.status_code == 200

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == ["C1"]

def test_session_activity_does_not_refresh_heartbeat(client):
    assert ingest_heartbeat(
        client,
        event_id="E1",
        timestamp="2026-11-02T08:20:00Z"
    ).status_code == 200

    assert ingest_session_event(
        client,
        event_id="E2",
        timestamp="2026-11-02T08:29:59Z",
        event_type="meter_value"
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == ["C1"]

def test_future_charger_excluded(client):
    assert ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:35:00Z"
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == []

def test_future_heartbeat_ignored(client):
    assert ingest_heartbeat(
        client, "E1", "C1",
        "2026-11-02T08:20:00Z"
    ).status_code == 200

    assert ingest_heartbeat(
        client, "E2", "C1",
        "2026-11-02T08:31:00Z"
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == ["C1"]

def test_known_charger_with_future_heartbeat(client):
    assert ingest_session_event(
        client,
        event_id="E1"
    ).status_code == 200

    assert ingest_heartbeat(
        client,
        event_id="E2",
        timestamp="2026-11-02T08:31:00Z"
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == ["C1"]

def test_query_before_all_events(client):
    assert ingest_heartbeat(client).status_code == 200

    response = query_offline(
        client,
        "2026-11-02T08:00:00Z"
    )

    assert response.status_code == 200
    assert response.json()["offline"] == []

def test_out_of_order_heartbeat(client):
    assert ingest_heartbeat(
        client, "E1", "C1",
        "2026-11-02T08:28:00Z"
    ).status_code == 200

    assert ingest_heartbeat(
        client, "E2", "C1",
        "2026-11-02T08:10:00Z"
    ).status_code == 200

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == []

def test_late_heartbeat_changes_result(client):
    assert ingest_heartbeat(
        client, "E1", "C1",
        "2026-11-02T08:20:00Z"
    ).status_code == 200

    before = query_offline(client)

    assert before.status_code == 200
    assert before.json()["offline"] == ["C1"]

    assert ingest_heartbeat(
        client, "E2", "C1",
        "2026-11-02T08:29:00Z"
    ).status_code == 200

    after = query_offline(client)

    assert after.status_code == 200
    assert after.json()["offline"] == []

def test_charger_becomes_offline_over_time(client, store):
    assert ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:25:00Z"
    ).status_code == 200

    before = query_offline(
        client,
        "2026-11-02T08:30:00Z"
    )

    after = query_offline(
        client,
        "2026-11-02T08:30:01Z"
    )

    assert before.status_code == 200
    assert after.status_code == 200

    assert before.json()["offline"] == []
    assert after.json()["offline"] == ["C1"]

    assert store.count() == 1

def test_charger_recovery(client):
    assert ingest_heartbeat(
        client, "E1", "C1",
        "2026-11-02T08:20:00Z"
    ).status_code == 200

    assert ingest_heartbeat(
        client, "E2", "C1",
        "2026-11-02T08:31:00Z"
    ).status_code == 200

    before = query_offline(client)

    after = query_offline(
        client,
        "2026-11-02T08:31:00Z"
    )

    assert before.status_code == 200
    assert after.status_code == 200

    assert before.json()["offline"] == ["C1"]
    assert after.json()["offline"] == []

def test_duplicate_event_does_not_change_result(client, store):
    first = ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:20:00Z"
    )

    assert first.status_code == 200
    assert first.json()["status"] == "accepted"

    before = query_offline(client)

    duplicate = ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:20:00Z"
    )

    assert duplicate.status_code == 200
    assert duplicate.json()["status"] == "duplicate"

    after = query_offline(client)

    assert before.status_code == 200
    assert after.status_code == 200

    assert before.json() == after.json()
    assert store.count() == 1

def test_unknown_event_does_not_onboard_charger(client, store):
    ingestion = client.post(
        "/events",
        json={
            "event_id": "E1",
            "type": "temperature_alert",
            "charger_id": "C1",
            "timestamp": "2026-11-02T08:20:00Z"
        }
    )

    assert ingestion.status_code == 200
    assert ingestion.json()["status"] == "ignored"

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == []

    assert store.count() == 0
    assert store.get_charger_ids() == []

def test_rejected_event_does_not_onboard_charger(client, store):
    ingestion = client.post(
        "/events",
        json={
            "event_id": "E1",
            "type": "heartbeat",
            "charger_id": "C1"
        }
    )

    assert ingestion.status_code == 400

    response = query_offline(client)

    assert response.status_code == 200
    assert response.json()["offline"] == []

    assert store.count() == 0
    assert store.get_charger_ids() == []

def test_query_does_not_modify_storage(client, store):
    assert ingest_heartbeat(
        client, "E1", "C1",
        "2026-11-02T08:28:00Z"
    ).status_code == 200

    assert ingest_heartbeat(
        client, "E2", "C1",
        "2026-11-02T08:10:00Z"
    ).status_code == 200

    before = store.get_charger_events_snapshot()

    for _ in range(5):
        response = query_offline(client)

        assert response.status_code == 200

    after = store.get_charger_events_snapshot()

    assert before == after
    assert store.count() == 2

def test_application_instances_are_isolated(client):
    assert ingest_heartbeat(
        client,
        timestamp="2026-11-02T08:20:00Z"
    ).status_code == 200

    original_response = query_offline(client)

    assert original_response.status_code == 200
    assert original_response.json()["offline"] == ["C1"]

    another_app = create_app()

    with TestClient(another_app) as another_client:
        response = query_offline(another_client)

        assert response.status_code == 200
        assert response.json()["offline"] == []