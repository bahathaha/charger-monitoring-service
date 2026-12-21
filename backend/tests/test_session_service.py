import pytest

from app.models import Event, SessionStatus
from app.services.event_store import EventStore
from app.services.session_service import get_session_status, get_session_statuses
from app.utils.timestamps import parse_timestamp


def event(event_id, kind, time, wh, charger="C1", session="S1"):
    return Event(
        event_id=event_id,
        type=kind,
        charger_id=charger,
        timestamp=parse_timestamp(f"2026-01-01T{time}"),
        session_id=session,
        meter_wh=wh,
    )


def store_with(*events):
    store = EventStore()
    for item in events:
        assert store.add_event(item)
    return store


START = event("start", "session_start", "10:00:00Z", 1000)
METER = event("meter", "meter_value", "10:10:00Z", 1250)
STOP = event("stop", "session_stop", "10:20:00Z", 1450)


def test_unknown_session():
    assert get_session_status(EventStore(), "S1") is None


@pytest.mark.parametrize("events", [(METER,), (STOP,), (STOP, METER)])
def test_missing_start_has_unknown_energy(events):
    store = store_with(*events)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C1", "missing_start", None
    )


def test_missing_start_uses_earliest_event_charger():
    earlier = event("z", "meter_value", "10:05:00Z", 1100, charger="C2")
    store = store_with(STOP, earlier)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C2", "missing_start", None
    )


def test_start_only_has_zero_energy():
    store = store_with(START)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C1", "in_progress", 0
    )


@pytest.mark.parametrize("reading, status, energy", [
    (METER, "in_progress", 250),
    (STOP, "completed", 450),
])
def test_late_start_resolves_missing_start(reading, status, energy):
    store = store_with(reading)
    assert get_session_status(store, "S1").status == "missing_start"
    assert store.add_event(START)
    assert get_session_status(store, "S1") == SessionStatus("S1", "C1", status, energy)


def test_late_stop_overrides_even_a_newer_meter():
    newer = event("new", "meter_value", "10:30:00Z", 1600)
    store = store_with(START, METER, newer)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C1", "in_progress", 600
    )
    assert store.add_event(STOP)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C1", "completed", 450
    )


@pytest.mark.parametrize("older_time, newer_time", [
    ("10:05:00Z", "10:15:00Z"),
    ("15:35:00+05:30", "06:15:00-04:00"),
    ("10:05:00.123455Z", "10:05:00.123456Z"),
])
def test_latest_meter_by_instant_not_arrival_or_largest_value(older_time, newer_time):
    newer = event("a", "meter_value", newer_time, 1300)
    older = event("z", "meter_value", older_time, 1500)
    store = store_with(newer, START, older)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C1", "in_progress", 300
    )


def test_earliest_start_and_latest_stop_determine_energy_and_charger():
    later_start = event("a", "session_start", "10:03:00Z", 1200, charger="C2")
    earlier_stop = event("z", "session_stop", "10:15:00Z", 1700)
    final_stop = event("b", "session_stop", "10:20:00Z", 1450, charger="C3")
    store = store_with(later_start, final_stop, START, earlier_stop)
    assert get_session_status(store, "S1") == SessionStatus(
        "S1", "C1", "completed", 450
    )


@pytest.mark.parametrize("kind, other, expected", [
    ("session_start", STOP, SessionStatus("S1", "C2", "completed", 350)),
    ("session_stop", START, SessionStatus("S1", "C1", "completed", 300)),
    ("meter_value", START, SessionStatus("S1", "C1", "in_progress", 300)),
    ("meter_value", None, SessionStatus("S1", "C2", "missing_start", None)),
])
def test_equal_instants_use_event_id_in_either_arrival_order(kind, other, expected):
    smaller = event("E10", kind, "10:10:00Z", 1100, charger="C2")
    larger = event("E2", kind, "11:10:00+01:00", 1300, charger="C3")
    for pair in [(smaller, larger), (larger, smaller)]:
        store = store_with(*pair)
        if other is not None:
            assert store.add_event(other)
        assert get_session_status(store, "S1") == expected


@pytest.mark.parametrize("kind, status", [
    ("meter_value", "in_progress"),
    ("session_stop", "completed"),
])
@pytest.mark.parametrize("wh, expected", [(1000, 0), (925, -75)])
def test_raw_integer_difference(kind, status, wh, expected):
    store = store_with(START, event("reading", kind, "10:10:00Z", wh))
    result = get_session_status(store, "S1")
    assert result == SessionStatus("S1", "C1", status, expected)
    assert type(result.energy_wh) is int


def test_duplicate_retries_leave_session_unchanged():
    store = store_with(START, METER, STOP)
    expected = SessionStatus("S1", "C1", "completed", 450)
    for retry in (STOP, START, METER):
        assert store.add_event(retry) is False
        assert get_session_status(store, "S1") == expected
    assert store.count() == 3


def test_sessions_are_isolated_even_on_the_same_charger():
    store = store_with(
        START,
        event("s2", "session_start", "10:01:00Z", 5000, session="S2"),
        event("s3", "session_stop", "10:02:00Z", 900, charger="C2", session="S3"),
        METER,
        event("end2", "session_stop", "10:30:00Z", 5080, session="S2"),
    )
    assert get_session_status(store, "S1") == SessionStatus("S1", "C1", "in_progress", 250)
    assert get_session_status(store, "S2") == SessionStatus("S2", "C1", "completed", 80)
    assert get_session_status(store, "S3") == SessionStatus("S3", "C2", "missing_start", None)
    assert get_session_status(store, "unknown") is None


def test_repeated_queries_preserve_events_and_arrival_order():
    arrivals = [STOP, START, METER]
    store = store_with(*arrivals)
    for _ in range(2):
        assert get_session_status(store, "S1") == SessionStatus(
            "S1", "C1", "completed", 450
        )
    assert store.count() == len(arrivals)
    assert store.get_session_events("S1") == arrivals
    assert store.get_charger_events_snapshot() == {"C1": arrivals}
    for item in arrivals:
        assert store.get_event(item.event_id) == item


def test_listing_empty_store():
    assert get_session_statuses(EventStore()) == []


def test_listing_sorts_lexically_and_matches_individual_lookups():
    store = store_with(
        event("stop2", "session_stop", "10:15:00Z", 900, charger="C2", session="S2"),
        STOP,
        event("start10", "session_start", "10:01:00Z", 5000, session="S10"),
        START,
        event("meter10", "meter_value", "10:02:00Z", 5080, session="S10"),
    )
    results = get_session_statuses(store)
    assert results == [
        SessionStatus("S1", "C1", "completed", 450),
        SessionStatus("S10", "C1", "in_progress", 80),
        SessionStatus("S2", "C2", "missing_start", None),
    ]
    for result in results:
        assert result == get_session_status(store, result.session_id)


def test_listing_reflects_late_events_and_ignores_retries():
    store = store_with(METER)
    assert get_session_statuses(store) == [SessionStatus("S1", "C1", "missing_start", None)]
    assert store.add_event(START)
    assert get_session_statuses(store) == [SessionStatus("S1", "C1", "in_progress", 250)]
    assert store.add_event(STOP)
    assert not store.add_event(STOP)
    assert get_session_statuses(store) == [SessionStatus("S1", "C1", "completed", 450)]
    assert store.get_session_events("S1") == [METER, START, STOP]


def test_listing_uses_one_snapshot_even_if_store_changes(monkeypatch):
    store = store_with(START)
    take_snapshot = store.get_session_events_snapshot

    def snapshot_then_write():
        snapshot = take_snapshot()
        assert store.add_event(STOP)
        assert store.add_event(event("new", "session_start", "10:30:00Z", 0, session="S2"))
        return snapshot

    monkeypatch.setattr(store, "get_session_events_snapshot", snapshot_then_write)
    assert get_session_statuses(store) == [SessionStatus("S1", "C1", "in_progress", 0)]
    assert get_session_status(store, "S1") == SessionStatus("S1", "C1", "completed", 450)
    assert get_session_status(store, "S2") == SessionStatus("S2", "C1", "in_progress", 0)
