from app.models import Event
from app.services.event_store import EventStore
from app.utils.timestamps import parse_timestamp


def create_event(
    event_id="E1",
    charger_id="C1",
    event_type="heartbeat",
    timestamp="2026-11-02T06:00:00Z",
    session_id=None,
    meter_wh=None
):
    return Event(
        event_id=event_id,
        type=event_type,
        charger_id=charger_id,
        timestamp=parse_timestamp(timestamp),
        session_id=session_id,
        meter_wh=meter_wh
    )


def test_add_event():
    store = EventStore()
    event = create_event()

    assert store.add_event(event) is True
    assert store.count() == 1


def test_duplicate_event():
    store = EventStore()
    event = create_event()

    assert store.add_event(event) is True
    assert store.add_event(event) is False
    assert store.count() == 1
    assert len(store.get_charger_events("C1")) == 1


def test_get_event():
    store = EventStore()
    event = create_event()

    store.add_event(event)

    assert store.get_event("E1") == event


def test_get_charger_events():
    store = EventStore()

    store.add_event(create_event("E1", "C1"))
    store.add_event(create_event("E2", "C1"))
    store.add_event(create_event("E3", "C2"))

    assert len(store.get_charger_events("C1")) == 2
    assert len(store.get_charger_events("C2")) == 1


def test_get_session_events():
    store = EventStore()

    store.add_event(create_event(
        event_id="E1",
        event_type="session_start",
        session_id="S1",
        meter_wh=1000
    ))

    store.add_event(create_event(
        event_id="E2",
        event_type="meter_value",
        session_id="S1",
        meter_wh=1500
    ))

    assert len(store.get_session_events("S1")) == 2


def test_unknown_ids():
    store = EventStore()

    assert store.get_event("UNKNOWN") is None
    assert store.get_charger_events("UNKNOWN") == []
    assert store.get_session_events("UNKNOWN") == []


def test_get_charger_ids():
    store = EventStore()

    store.add_event(create_event("E1", "C1"))
    store.add_event(create_event("E2", "C2"))
    store.add_event(create_event("E3", "C1"))

    assert set(store.get_charger_ids()) == {"C1", "C2"}


def test_out_of_order_events():
    store = EventStore()

    later = create_event(
        event_id="E1",
        timestamp="2026-11-02T06:10:00Z"
    )

    earlier = create_event(
        event_id="E2",
        timestamp="2026-11-02T06:00:00Z"
    )

    store.add_event(later)
    store.add_event(earlier)

    events = store.get_charger_events("C1")

    assert len(events) == 2
    assert events == [later, earlier]

    ordered = sorted(events, key=lambda event: event.timestamp)

    assert ordered == [earlier, later]


def test_storage_encapsulation():
    store = EventStore()

    store.add_event(create_event())

    events = store.get_charger_events("C1")
    events.clear()

    assert len(store.get_charger_events("C1")) == 1


def test_duplicate_session_event():
    store = EventStore()

    event = create_event(
        event_type="session_start",
        session_id="S1",
        meter_wh=1000
    )

    store.add_event(event)
    store.add_event(event)

    assert len(store.get_session_events("S1")) == 1
    assert store.count() == 1