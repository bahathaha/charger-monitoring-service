from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.models import Event
from app.services.event_store import EventStore
from app.utils.timestamps import parse_timestamp

#Helper function
def create_event(
    event_id,
    charger_id="C1",
    timestamp="2026-11-02T06:00:00Z"
):
    return Event(
        event_id=event_id,
        type="heartbeat",
        charger_id=charger_id,
        timestamp=parse_timestamp(timestamp)
    )

#Empty storage
def test_empty_snapshot():
    store = EventStore()

    snapshot = store.get_charger_events_snapshot()

    assert snapshot == {}

#Multiple chargers
def test_snapshot_contains_all_chargers():
    store = EventStore()

    event1 = create_event("E1", "C1")
    event2 = create_event("E2", "C1")
    event3 = create_event("E3", "C2")

    store.add_event(event1)
    store.add_event(event2)
    store.add_event(event3)

    snapshot = store.get_charger_events_snapshot()

    assert snapshot == {
        "C1": [event1, event2],
        "C2": [event3]
    }

#Duplicate events
def test_snapshot_excludes_duplicates():
    store = EventStore()

    event = create_event("E1")

    store.add_event(event)
    store.add_event(event)
    store.add_event(event)

    snapshot = store.get_charger_events_snapshot()

    assert snapshot == {
        "C1": [event]
    }

#Out-of-order events
def test_snapshot_preserves_arrival_order():
    store = EventStore()

    event1 = create_event(
        "E1",
        timestamp="2026-11-02T08:00:00Z"
    )

    event2 = create_event(
        "E2",
        timestamp="2026-11-02T06:00:00Z"
    )

    event3 = create_event(
        "E3",
        timestamp="2026-11-02T07:00:00Z"
    )

    store.add_event(event1)
    store.add_event(event2)
    store.add_event(event3)

    snapshot = store.get_charger_events_snapshot()

    assert snapshot["C1"] == [
        event1,
        event2,
        event3
    ]

#Snapshot isolation from new events
def test_snapshot_unaffected_by_new_events():
    store = EventStore()

    event1 = create_event("E1")
    event2 = create_event("E2")

    store.add_event(event1)

    snapshot = store.get_charger_events_snapshot()

    store.add_event(event2)

    assert snapshot["C1"] == [event1]

    assert store.get_charger_events("C1") == [
        event1,
        event2
    ]

#Snapshot isolation from new chargers
def test_snapshot_unaffected_by_new_chargers():
    store = EventStore()

    store.add_event(
        create_event("E1", "C1")
    )

    snapshot = store.get_charger_events_snapshot()

    store.add_event(
        create_event("E2", "C2")
    )

    assert set(snapshot.keys()) == {"C1"}

    assert set(store.get_charger_ids()) == {
        "C1",
        "C2"
    }

#External dictionary modification
def test_snapshot_dictionary_modification_is_safe():
    store = EventStore()

    event = create_event("E1")

    store.add_event(event)

    snapshot = store.get_charger_events_snapshot()

    snapshot.clear()

    assert snapshot == {}

    assert store.count() == 1

    assert store.get_charger_events("C1") == [
        event
    ]

#External liist modification
def test_snapshot_list_modification_is_safe():
    store = EventStore()

    event1 = create_event("E1")
    event2 = create_event("E2")

    store.add_event(event1)

    snapshot = store.get_charger_events_snapshot()

    snapshot["C1"].append(event2)

    assert len(snapshot["C1"]) == 2

    assert store.count() == 1

    assert store.get_charger_events("C1") == [
        event1
    ]

#Concurrent snapshot consistency
def test_snapshot_consistency_during_concurrent_insertion():
    store = EventStore()

    barrier = Barrier(2)

    def insert_events():
        barrier.wait(timeout=10)

        for i in range(500):
            event = create_event(
                event_id=f"E{i}",
                charger_id=f"C{i % 5}"
            )

            store.add_event(event)

    def read_snapshots():
        barrier.wait(timeout=10)

        for _ in range(100):
            snapshot = store.get_charger_events_snapshot()

            all_event_ids = set()

            for charger_id, events in snapshot.items():

                for event in events:
                    assert event.charger_id == charger_id

                    assert event.event_id not in all_event_ids

                    all_event_ids.add(event.event_id)

            expected_ids = {
                f"E{i}"
                for i in range(len(all_event_ids))
            }

            assert all_event_ids == expected_ids

    with ThreadPoolExecutor(max_workers=2) as executor:

        writer = executor.submit(insert_events)
        reader = executor.submit(read_snapshots)

        writer.result()
        reader.result()

    final_snapshot = store.get_charger_events_snapshot()

    assert store.count() == 500
    assert len(final_snapshot) == 5

    for events in final_snapshot.values():
        assert len(events) == 100