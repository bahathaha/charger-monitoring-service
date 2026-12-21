import pytest
from fastapi.testclient import TestClient

from main import create_app


START = "2026-01-01T10:00:00Z"
AT = "2026-01-01T10:05:00Z"
LATER = "2026-01-01T10:10:00Z"


@pytest.fixture
def client():
    with TestClient(create_app(), follow_redirects=False) as api:
        yield api


def post(client, key, charger, timestamp, kind="heartbeat", expected="accepted"):
    payload = dict(event_id=key, charger_id=charger, timestamp=timestamp, type=kind)
    if kind != "heartbeat":
        payload.update(session_id="S1", meter_wh=100)
    response = client.post("/events", json=payload)
    assert response.status_code == 200
    assert response.json() == {"status": expected}


def listing(client, at=None):
    response = client.get("/chargers", params={} if at is None else {"at": at})
    assert response.status_code == 200
    return response.json()


def test_empty_store_preserves_explicit_time_only(client):
    assert listing(client) == {"at": None, "chargers": []}
    assert listing(client, AT) == {"at": AT, "chargers": []}
    assert client.get("/chargers/offline").status_code == 400


@pytest.mark.parametrize("at", ["", "invalid", "2026-01-01T10:05:00"])
def test_bad_at_is_not_treated_as_omitted(client, at):
    response = client.get("/chargers", params={"at": at})
    assert response.status_code == 400
    assert set(response.json()) == {"detail"}


@pytest.mark.parametrize("kind", ["heartbeat", "session_start", "meter_value", "session_stop"])
def test_default_uses_maximum_valid_instant_across_chargers(client, kind):
    post(client, "latest", "C2", LATER, kind)
    post(client, "older", "C10", "2026-01-01T15:30:00+05:30")
    assert listing(client) == {
        "at": LATER,
        "chargers": [
            dict(charger_id="C10", status="offline", first_seen=START, last_heartbeat=START),
            dict(charger_id="C2", first_seen=LATER,
                 status="online" if kind == "heartbeat" else "offline",
                 last_heartbeat=LATER if kind == "heartbeat" else None),
        ],
    }


def test_retries_ignored_and_rejected_events_do_not_move_snapshot(client):
    post(client, "a", "C1", START)
    before = listing(client)
    post(client, "a", "C1", START, expected="duplicate")
    post(client, "b", "C2", LATER, "unsupported", expected="ignored")
    bad = dict(event_id="c", charger_id="C3", timestamp=LATER, type="session_stop")
    assert client.post("/events", json=bad).status_code == 400
    assert listing(client) == before


@pytest.mark.parametrize("at, utc, status", [
    ("2026-01-01T15:35:00+05:30", AT, "online"),
    ("2026-01-01T06:05:00.000001-04:00", "2026-01-01T10:05:00.000001Z", "offline"),
])
def test_historical_listing_matches_offline_endpoint(client, at, utc, status):
    post(client, "a", "C1", START)
    post(client, "b", "C1", AT, "meter_value")
    post(client, "c", "C1", LATER)
    post(client, "d", "C2", AT, "session_start")
    post(client, "e", "C3", LATER)
    result = listing(client, at)
    assert result == {
        "at": utc,
        "chargers": [
            dict(charger_id="C1", first_seen=START, last_heartbeat=START, status=status),
            dict(charger_id="C2", first_seen=AT, last_heartbeat=None, status="offline"),
        ],
    }
    offline = client.get("/chargers/offline", params={"at": at})
    assert offline.status_code == 200
    assert offline.json() == {
        "at": utc,
        "offline": [c["charger_id"] for c in result["chargers"] if c["status"] == "offline"],
    }


def test_late_events_revise_first_seen_and_latest_eligible_heartbeat(client):
    post(client, "a", "C1", AT, "session_start")
    assert listing(client, AT)["chargers"][0]["status"] == "offline"
    post(client, "b", "C1", "2026-01-01T10:04:00.123456Z")
    post(client, "c", "C1", START)
    assert listing(client, AT)["chargers"] == [
        dict(charger_id="C1", status="online", first_seen=START,
             last_heartbeat="2026-01-01T10:04:00.123456Z")
    ]


def test_charger_listing_is_isolated_between_apps(client):
    post(client, "a", "C1", START)
    with TestClient(create_app()) as other:
        assert listing(other) == {"at": None, "chargers": []}
    assert listing(client)["at"] == START
