import pytest

from app.models import ChargerStatus, Event
from app.services.event_store import EventStore
from app.services.charger_service import (
    get_charger_listing,
    get_charger_statuses,
    get_offline_chargers
)
from app.utils.timestamps import parse_timestamp

#Helper function and query timestamp
QUERY_TIME = parse_timestamp("2026-11-02T08:30:00Z")


def create_event(
    event_id,
    charger_id="C1",
    timestamp="2026-11-02T08:28:00Z",
    event_type="heartbeat"
):
    is_session_event = event_type != "heartbeat"

    return Event(
        event_id=event_id,
        type=event_type,
        charger_id=charger_id,
        timestamp=parse_timestamp(timestamp),
        session_id="S1" if is_session_event else None,
        meter_wh=1000 if is_session_event else None
    )


@pytest.mark.parametrize("at", [None, QUERY_TIME])
def test_empty_listing_preserves_requested_time(at):
    assert get_charger_listing(EventStore(), at) == (at, [])


@pytest.mark.parametrize("kind", ["heartbeat", "session_start", "meter_value", "session_stop"])
def test_listing_defaults_to_latest_instant_across_all_event_types(kind):
    store = EventStore()
    latest = create_event("E1", "C2", "2026-11-02T08:30:00.001Z", kind)
    older = create_event("E2", "C1", "2026-11-02T13:55:00+05:30")
    store.add_event(latest)
    store.add_event(older)

    at, statuses = get_charger_listing(store)

    assert at == latest.timestamp
    # The older heartbeat is 300.001 seconds before the default time.
    assert statuses == [
        ChargerStatus("C1", "offline", older.timestamp, older.timestamp),
        ChargerStatus(
            "C2",
            "online" if kind == "heartbeat" else "offline",
            latest.timestamp if kind == "heartbeat" else None,
            latest.timestamp,
        ),
    ]


def test_explicit_listing_ignores_future_events_and_includes_timeout_boundary():
    store = EventStore()
    heartbeat = create_event("E1", "C1", "2026-11-02T08:25:00Z")
    store.add_event(heartbeat)
    store.add_event(create_event("E2", "C1", "2026-11-02T08:31:00Z"))
    store.add_event(create_event("E3", "C2", "2026-11-02T08:32:00Z"))

    at, statuses = get_charger_listing(store, QUERY_TIME)

    assert at == QUERY_TIME
    assert statuses == [ChargerStatus("C1", "online", heartbeat.timestamp, heartbeat.timestamp)]
    assert statuses == get_charger_statuses(store, QUERY_TIME)
    assert get_offline_chargers(store, QUERY_TIME) == []


def test_default_time_and_statuses_use_one_snapshot(monkeypatch):
    store = EventStore()
    original = create_event("E1")
    store.add_event(original)
    take_snapshot = store.get_charger_events_snapshot

    def snapshot_then_write():
        snapshot = take_snapshot()
        assert store.add_event(create_event("E2", "C2", "2026-11-02T08:27:00Z"))
        assert store.add_event(create_event("E3", "C3", "2026-11-02T08:40:00Z"))
        return snapshot

    monkeypatch.setattr(store, "get_charger_events_snapshot", snapshot_then_write)
    at, statuses = get_charger_listing(store)

    assert at == original.timestamp
    assert statuses == [ChargerStatus("C1", "online", original.timestamp, original.timestamp)]
    assert store.count() == 3


def test_empty_store():
    store = EventStore()

    assert get_charger_statuses(store, QUERY_TIME) == []
    assert get_offline_chargers(store, QUERY_TIME) == []

def test_online_charger():
    store = EventStore()

    event = create_event("E1")
    store.add_event(event)

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert len(statuses) == 1
    assert statuses[0].charger_id == "C1"
    assert statuses[0].status == "online"
    assert statuses[0].last_heartbeat == event.timestamp
    assert statuses[0].first_seen == event.timestamp

    assert get_offline_chargers(store, QUERY_TIME) == []

def test_offline_charger():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:20:00Z"
        )
    )

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert len(statuses) == 1
    assert statuses[0].status == "offline"

    assert get_offline_chargers(store, QUERY_TIME) == ["C1"]

@pytest.mark.parametrize(
    "timestamp, expected_status",
    [
        ("2026-11-02T08:30:00Z", "online"),
        ("2026-11-02T08:25:01Z", "online"),
        ("2026-11-02T08:25:00.001Z", "online"),
        ("2026-11-02T08:25:00Z", "online"),
        ("2026-11-02T08:24:59.999Z", "offline"),
        ("2026-11-02T08:24:59Z", "offline")
    ]
)
def test_heartbeat_timeout_boundary(
    timestamp, expected_status
):
    store = EventStore()

    store.add_event(
        create_event("E1", timestamp=timestamp)
    )

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert len(statuses) == 1
    assert statuses[0].status == expected_status

    expected_offline = (
        ["C1"] if expected_status == "offline" else []
    )

    assert get_offline_chargers(
        store, QUERY_TIME
    ) == expected_offline

@pytest.mark.parametrize(
    "event_type",
    [
        "session_start",
        "meter_value",
        "session_stop"
    ]
)
def test_charger_without_heartbeat(event_type):
    store = EventStore()

    event = create_event(
        "E1",
        event_type=event_type
    )

    store.add_event(event)

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert len(statuses) == 1
    assert statuses[0].status == "offline"
    assert statuses[0].last_heartbeat is None
    assert statuses[0].first_seen == event.timestamp

    assert get_offline_chargers(
        store, QUERY_TIME
    ) == ["C1"]

def test_session_activity_does_not_refresh_heartbeat():
    store = EventStore()

    heartbeat = create_event(
        "E1",
        timestamp="2026-11-02T08:20:00Z"
    )

    store.add_event(heartbeat)

    store.add_event(
        create_event(
            "E2",
            timestamp="2026-11-02T08:29:00Z",
            event_type="meter_value"
        )
    )

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert statuses[0].status == "offline"

    assert statuses[0].last_heartbeat == (
        heartbeat.timestamp
    )

def test_future_charger_is_excluded():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:31:00Z"
        )
    )

    assert get_charger_statuses(store, QUERY_TIME) == []

    assert get_offline_chargers(store, QUERY_TIME) == []

def test_future_heartbeat_is_ignored():
    store = EventStore()

    old_heartbeat = create_event(
        "E1",
        timestamp="2026-11-02T08:20:00Z"
    )

    future_heartbeat = create_event(
        "E2",
        timestamp="2026-11-02T08:31:00Z"
    )

    store.add_event(old_heartbeat)
    store.add_event(future_heartbeat)

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert statuses[0].status == "offline"

    assert statuses[0].last_heartbeat == (
        old_heartbeat.timestamp
    )

def test_known_charger_with_future_heartbeat():
    store = EventStore()

    session_event = create_event(
        "E1",
        timestamp="2026-11-02T08:27:00Z",
        event_type="session_start"
    )

    store.add_event(session_event)

    store.add_event(
        create_event(
            "E2",
            timestamp="2026-11-02T08:31:00Z"
        )
    )

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert len(statuses) == 1
    assert statuses[0].status == "offline"
    assert statuses[0].last_heartbeat is None
    assert statuses[0].first_seen == session_event.timestamp

def test_charger_first_seen_at_query_time():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:30:00Z",
            event_type="session_stop"
        )
    )

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert len(statuses) == 1
    assert statuses[0].first_seen == QUERY_TIME
    assert statuses[0].status == "offline"

def test_out_of_order_heartbeats():
    store = EventStore()

    latest = create_event(
        "E1",
        timestamp="2026-11-02T08:28:00Z"
    )

    earliest = create_event(
        "E2",
        timestamp="2026-11-02T08:10:00Z"
    )

    middle = create_event(
        "E3",
        timestamp="2026-11-02T08:20:00Z"
    )

    store.add_event(latest)
    store.add_event(earliest)
    store.add_event(middle)

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert statuses[0].status == "online"
    assert statuses[0].last_heartbeat == latest.timestamp
    assert statuses[0].first_seen == earliest.timestamp

def test_first_seen_uses_all_event_types():
    store = EventStore()

    heartbeat = create_event(
        "E1",
        timestamp="2026-11-02T08:28:00Z"
    )

    session_event = create_event(
        "E2",
        timestamp="2026-11-02T08:10:00Z",
        event_type="session_start"
    )

    store.add_event(heartbeat)
    store.add_event(session_event)

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert statuses[0].first_seen == session_event.timestamp
    assert statuses[0].last_heartbeat == heartbeat.timestamp
    assert statuses[0].status == "online"

def test_charger_becomes_offline_over_time():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:25:00Z"
        )
    )

    online_time = parse_timestamp(
        "2026-11-02T08:30:00Z"
    )

    offline_time = parse_timestamp(
        "2026-11-02T08:30:01Z"
    )

    assert get_offline_chargers(store, online_time) == []

    assert get_offline_chargers(
        store, offline_time
    ) == ["C1"]

    assert store.count() == 1

def test_late_heartbeat_updates_historical_result():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:20:00Z"
        )
    )

    assert get_offline_chargers(
        store, QUERY_TIME
    ) == ["C1"]

    store.add_event(
        create_event(
            "E2",
            timestamp="2026-11-02T08:29:00Z"
        )
    )

    assert get_offline_chargers(store, QUERY_TIME) == []

def test_charger_recovery():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:20:00Z"
        )
    )

    store.add_event(
        create_event(
            "E2",
            timestamp="2026-11-02T08:31:00Z"
        )
    )

    assert get_offline_chargers(
        store, QUERY_TIME
    ) == ["C1"]

    recovery_time = parse_timestamp(
        "2026-11-02T08:31:00Z"
    )

    assert get_offline_chargers(store, recovery_time) == []

def test_timezone_equivalence():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T13:55:00+05:30"
        )
    )

    utc_query = parse_timestamp(
        "2026-11-02T08:30:00Z"
    )

    ist_query = parse_timestamp(
        "2026-11-02T14:00:00+05:30"
    )

    utc_result = get_charger_statuses(store, utc_query)
    ist_result = get_charger_statuses(store, ist_query)

    assert utc_result == ist_result
    assert utc_result[0].status == "online"

def test_multiple_chargers_with_mixed_statuses():
    store = EventStore()

    store.add_event(
        create_event(
            "E1", "C3",
            timestamp="2026-11-02T08:20:00Z"
        )
    )

    store.add_event(
        create_event(
            "E2", "C1",
            timestamp="2026-11-02T08:28:00Z"
        )
    )

    store.add_event(
        create_event(
            "E3", "C2",
            event_type="session_start"
        )
    )

    store.add_event(
        create_event(
            "E4", "C4",
            timestamp="2026-11-02T08:35:00Z"
        )
    )

    statuses = get_charger_statuses(store, QUERY_TIME)

    assert [
        (charger.charger_id, charger.status)
        for charger in statuses
    ] == [
        ("C1", "online"),
        ("C2", "offline"),
        ("C3", "offline")
    ]

    assert get_offline_chargers(
        store, QUERY_TIME
    ) == ["C2", "C3"]

def test_offline_chargers_are_sorted():
    store = EventStore()

    charger_ids = ["CHG-591", "CHG-103", "CHG-402"]

    for i, charger_id in enumerate(charger_ids):
        store.add_event(
            create_event(
                f"E{i}",
                charger_id,
                timestamp="2026-11-02T08:20:00Z"
            )
        )

    assert get_offline_chargers(
        store, QUERY_TIME
    ) == [
        "CHG-103",
        "CHG-402",
        "CHG-591"
    ]

def test_duplicate_heartbeat_does_not_change_status():
    store = EventStore()

    event = create_event("E1")

    store.add_event(event)

    original = get_charger_statuses(store, QUERY_TIME)

    store.add_event(event)
    store.add_event(event)

    updated = get_charger_statuses(store, QUERY_TIME)

    assert original == updated
    assert store.count() == 1

def test_status_query_does_not_modify_storage():
    store = EventStore()

    store.add_event(
        create_event(
            "E1",
            timestamp="2026-11-02T08:28:00Z"
        )
    )

    store.add_event(
        create_event(
            "E2",
            timestamp="2026-11-02T08:10:00Z"
        )
    )

    before = store.get_charger_events_snapshot()

    get_charger_statuses(store, QUERY_TIME)
    get_offline_chargers(store, QUERY_TIME)

    after = store.get_charger_events_snapshot()

    assert before == after
    assert store.count() == 2
