from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.models import Event
from app.services.event_store import EventStore
from app.utils.timestamps import parse_timestamp


def reading(index, session_id="S1"):
    return Event(
        event_id=f"E{index}",
        type="meter_value",
        charger_id="C1",
        timestamp=parse_timestamp(f"2026-01-01T10:00:{index:02}Z"),
        session_id=session_id,
        meter_wh=1000 + index,
    )


def test_empty_store_and_heartbeat_only_store_have_no_sessions():
    store = EventStore()
    assert store.get_session_events_snapshot() == {}
    store.add_event(Event("H1", "heartbeat", "C1", parse_timestamp("2026-01-01T10:00:00Z")))
    assert store.get_session_events_snapshot() == {}


def test_groups_unique_events_by_session_in_arrival_order():
    store = EventStore()
    later = reading(3)
    other = reading(2, "S2")
    earlier = reading(1)
    for event in (later, other, earlier, later):
        store.add_event(event)

    snapshot = store.get_session_events_snapshot()
    assert snapshot == {"S1": [later, earlier], "S2": [other]}
    assert snapshot["S1"][0] is later


def test_later_writes_do_not_change_existing_snapshot():
    store = EventStore()
    store.add_event(reading(1))
    before = store.get_session_events_snapshot()
    store.add_event(reading(2))
    store.add_event(reading(3, "S2"))

    assert before == {"S1": [reading(1)]}
    assert store.get_session_events_snapshot() == {
        "S1": [reading(1), reading(2)],
        "S2": [reading(3, "S2")],
    }


def test_mutating_snapshot_does_not_change_store_or_other_snapshots():
    store = EventStore()
    store.add_event(reading(1))
    original = store.get_session_events_snapshot()
    edited = store.get_session_events_snapshot()
    edited["S1"].clear()
    edited.clear()

    assert original == {"S1": [reading(1)]}
    assert store.get_session_events("S1") == [reading(1)]
    assert store.get_session_events_snapshot() == original


def test_concurrent_snapshots_match_a_prefix_of_the_write_sequence():
    store = EventStore()
    events = [reading(i, f"S{i % 3}") for i in range(60)]
    barrier = Barrier(2, timeout=10)

    def write():
        for event in events:
            barrier.wait()
            store.add_event(event)
            barrier.wait()

    snapshots = []
    with ThreadPoolExecutor(max_workers=1) as executor:
        writer = executor.submit(write)
        for _ in events:
            barrier.wait()
            snapshots.append(store.get_session_events_snapshot())
            barrier.wait()
        writer.result()

    # Each snapshot can fall immediately before or after its round's insert.
    for index, snapshot in enumerate(snapshots):
        size = sum(len(group) for group in snapshot.values())
        assert size in (index, index + 1)
        expected = {}
        for event in events[:size]:
            expected.setdefault(event.session_id, []).append(event)
        assert snapshot == expected
    assert store.count() == len(events)
