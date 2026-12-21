from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import get_event_store
from app.services.event_store import EventStore
from app.services.charger_service import get_charger_listing, get_offline_chargers
from app.utils.timestamps import parse_timestamp, format_timestamp


router = APIRouter(
    prefix="/chargers",
    tags=["Chargers"]
)


def _parse_at(at: str) -> datetime:
    try:
        return parse_timestamp(at)
    except (ValueError, OverflowError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("", responses={400: {"description": "Invalid query timestamp"}})
def list_chargers(
    at: str | None = Query(
        default=None,
        description="ISO-8601 timestamp with offset. Defaults to the latest stored event time."
    ),
    store: EventStore = Depends(get_event_store)
):
    """List chargers known at the selected time, sorted by charger ID."""
    query_time = _parse_at(at) if at is not None else None
    effective_time, statuses = get_charger_listing(store, query_time)
    return {
        "at": format_timestamp(effective_time) if effective_time is not None else None,
        "chargers": [
            {
                "charger_id": charger.charger_id,
                "status": charger.status,
                "last_heartbeat": (
                    format_timestamp(charger.last_heartbeat)
                    if charger.last_heartbeat is not None else None
                ),
                "first_seen": format_timestamp(charger.first_seen)
            }
            for charger in statuses
        ]
    }


@router.get("/offline", status_code=200)
def offline_chargers(
    at: str | None = Query(
        default=None,
        description="ISO-8601 timestamp with timezone offset"
    ),
    store: EventStore = Depends(get_event_store)
):
    """Return chargers that are offline at the requested time."""

    if at is None:
        raise HTTPException(
            status_code=400,
            detail="Missing required query parameter: at"
        )

    query_time = _parse_at(at)
    offline = get_offline_chargers(store, query_time)

    return {
        "at": format_timestamp(query_time),
        "offline": offline
    }
