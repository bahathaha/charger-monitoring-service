from main import create_app

from app.models import Event
from app.services.event_store import EventStore
from app.utils.timestamps import parse_timestamp


def test_app_has_event_store():
    app = create_app()

    assert isinstance(
        app.state.event_store,
        EventStore
    )


def test_app_store_initially_empty():
    app = create_app()

    assert app.state.event_store.count() == 0


def test_application_instances_are_independent():
    app1 = create_app()
    app2 = create_app()

    assert app1.state.event_store is not app2.state.event_store


def test_application_storage_isolation():
    app1 = create_app()
    app2 = create_app()

    event = Event(
        event_id="E1",
        type="heartbeat",
        charger_id="C1",
        timestamp=parse_timestamp(
            "2026-11-02T06:00:00Z"
        )
    )

    app1.state.event_store.add_event(event)

    assert app1.state.event_store.count() == 1
    assert app2.state.event_store.count() == 0