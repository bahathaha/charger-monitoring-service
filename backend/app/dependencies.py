from fastapi import Request

from app.services.event_store import EventStore


def get_event_store(request: Request) -> EventStore:
    """Retrieve the shared EventStore instance."""

    return request.app.state.event_store