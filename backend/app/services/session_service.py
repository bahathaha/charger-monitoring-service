from datetime import datetime

from app.models import Event, SessionStatus
from app.services.event_store import EventStore


def _event_key(event: Event) -> tuple[datetime, str]:
    """Break timestamp ties by event ID so arrival order cannot affect selection."""
    return event.timestamp, event.event_id


def get_session_status(
    store: EventStore,
    session_id: str
) -> SessionStatus | None:
    """Reconstruct a session from one snapshot of its validated events."""
    return _reconstruct_session(session_id, store.get_session_events(session_id))


def get_session_statuses(store: EventStore) -> list[SessionStatus]:
    """Return sessions in lexical ID order from one consistent snapshot."""
    snapshot = store.get_session_events_snapshot()
    statuses = []
    for session_id in sorted(snapshot):
        result = _reconstruct_session(session_id, snapshot[session_id])
        if result is not None:
            statuses.append(result)
    return statuses


def _reconstruct_session(
    session_id: str,
    events: list[Event]
) -> SessionStatus | None:
    """Calculate one session's status without reading from the store."""
    if not events:
        return None

    earliest = events[0]
    start = None
    stop = None
    latest_meter = None

    for event in events:
        key = _event_key(event)
        if key < _event_key(earliest):
            earliest = event

        if event.type == "session_start":
            if start is None or key < _event_key(start):
                start = event
        elif event.type == "session_stop":
            if stop is None or key > _event_key(stop):
                stop = event
        elif event.type == "meter_value":
            if latest_meter is None or key > _event_key(latest_meter):
                latest_meter = event

    if start is None:
        return SessionStatus(
            session_id=session_id,
            charger_id=earliest.charger_id,
            status="missing_start",
            energy_wh=None
        )

    # A stop is authoritative even when a meter reading has a later timestamp.
    reading = stop if stop is not None else latest_meter
    energy_wh = 0
    if reading is not None:
        # The validator requires integer readings on all session events.
        assert start.meter_wh is not None and reading.meter_wh is not None
        energy_wh = reading.meter_wh - start.meter_wh

    return SessionStatus(
        session_id=session_id,
        charger_id=start.charger_id,
        status="completed" if stop is not None else "in_progress",
        energy_wh=energy_wh
    )
