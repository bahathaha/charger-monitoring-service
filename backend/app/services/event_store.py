from threading import Lock
from app.models import Event

class EventStore:

    def __init__(self):
        self._events_by_id: dict[str, Event] = {}
        self._events_by_charger: dict[str, list[Event]] = {}
        self._events_by_session: dict[str, list[Event]] = {}

        self._lock = Lock()

    def add_event(self, event: Event) -> bool:
        """Store an event. Return False if it is a duplicate"""

        with self._lock:
            if event.event_id in self._events_by_id:
                return False

            self._events_by_id[event.event_id] = event

            self._events_by_charger.setdefault(
                event.charger_id, []
            ).append(event)

            if event.session_id is not None:
                self._events_by_session.setdefault(
                    event.session_id, []
                ).append(event)

            return True

    def get_event(self, event_id: str) -> Event | None:
        """Retrieve an event by its ID"""
        with self._lock:
            return self._events_by_id.get(event_id)

    def get_charger_events(self, charger_id:str) -> list[Event]:
        """Retrieve all events for a specific charger"""

        with self._lock:
            return self._events_by_charger.get(charger_id, []).copy()

    def get_session_events(self, session_id: str) -> list[Event]:
        """Retrieve all events belonging to a session."""

        with self._lock:
            return self._events_by_session.get(session_id, []).copy()

    def get_session_events_snapshot(self) -> dict[str, list[Event]]:
        """Copy all session lists under one lock, preserving arrival order."""
        with self._lock:
            return {
                session_id: events.copy()
                for session_id, events in self._events_by_session.items()
            }

    def get_charger_ids(self) -> list[str]:
        """Retrieve all known charger IDs."""

        with self._lock:
            return list(self._events_by_charger.keys())

    def get_charger_events_snapshot(self) -> dict[str, list[Event]]:
        """Return a consistent snapshot of all charger events."""

        with self._lock:
            return {
                charger_id: events.copy()
                for charger_id, events
                in self._events_by_charger.items()
            }

    def count(self) -> int:
        """Return the total number of unique stored events."""

        with self._lock:
            return len(self._events_by_id)
