from fastapi import APIRouter, Depends, HTTPException, Query

from app.dependencies import get_event_store
from app.services.event_store import EventStore
from app.services.charger_service import get_offline_chargers
from app.utils.timestamps import parse_timestamp, format_timestamp


router = APIRouter(
    prefix="/chargers",
    tags=["Chargers"]
)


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

    try:
        query_time = parse_timestamp(at)

    except (ValueError, OverflowError) as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    offline = get_offline_chargers(store, query_time)

    return {
        "at": format_timestamp(query_time),
        "offline": offline
    }