from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from app.models import Event
from app.services.event_store import EventStore
from app.utils.timestamps import parse_timestamp

#Helper function
def create_event(
    event_id,
    charger_id="C1",
    session_id="S1"
):
    return Event(
        event_id=event_id,
        type="meter_value",
        charger_id=charger_id,
        timestamp=parse_timestamp("2026-11-02T06:00:00Z"),
        session_id=session_id,
        meter_wh=1000
    )

#Test simultaneous duplicate insertion
def test_concurrent_duplicate_insertion():
    store = EventStore()
    event = create_event("E1")

    barrier = Barrier(10)

    def insert_event(_):
        barrier.wait(timeout=10)
        return store.add_event(event)

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(insert_event, range(10))
        )

    assert results.count(True) == 1
    assert results.count(False) == 9

    assert store.count() == 1
    assert len(store.get_charger_events("C1")) == 1
    assert len(store.get_session_events("S1")) == 1

#Test concurrent unique event insertion
def test_concurrent_unique_insertions():
    store = EventStore()

    events = [
        create_event(f"E{i}")
        for i in range(1000)
    ]

    with ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(store.add_event, events)
        )

    assert all(results)

    assert store.count() == 1000
    assert len(store.get_charger_events("C1")) == 1000
    assert len(store.get_session_events("S1")) == 1000

    stored_ids = {
        event.event_id
        for event in store.get_charger_events("C1")
    }

    assert stored_ids == {
        f"E{i}" for i in range(1000)
    }

#Test concurrent mixed insertions
def test_concurrent_mixed_insertions():
    store = EventStore()

    unique_events = [
        create_event(
            event_id=f"E{i}",
            charger_id=f"C{i % 5}",
            session_id=f"S{i % 10}"
        )
        for i in range(100)
    ]

    events = unique_events * 5

    with ThreadPoolExecutor(max_workers=20) as executor:
        results = list(
            executor.map(store.add_event, events)
        )

    assert results.count(True) == 100
    assert results.count(False) == 400

    assert store.count() == 100
    assert len(store.get_charger_ids()) == 5

    for i in range(5):
        assert len(
            store.get_charger_events(f"C{i}")
        ) == 20

    for i in range(10):
        assert len(
            store.get_session_events(f"S{i}")
        ) == 10

#Test concurrent reads and writes
def test_concurrent_reads_and_writes():
    store = EventStore()

    def write_event(i):
        return store.add_event(
            create_event(f"E{i}")
        )

    def read_events():
        events = store.get_charger_events("C1")

        event_ids = {
            event.event_id for event in events
        }

        assert len(event_ids) == len(events)

        for event in events:
            assert event.charger_id == "C1"

    with ThreadPoolExecutor(max_workers=10) as executor:
        futures = []

        for i in range(100):
            futures.append(
                executor.submit(write_event, i)
            )

            futures.append(
                executor.submit(read_events)
            )

        for future in futures:
            future.result()

    assert store.count() == 100
    assert len(store.get_charger_events("C1")) == 100
    assert len(store.get_session_events("S1")) == 100