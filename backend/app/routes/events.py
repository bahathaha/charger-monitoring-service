from fastapi import APIRouter, Depends, HTTPException, Request

from app.dependencies import get_event_store
from app.services.event_store import EventStore
from app.utils.event_validator import (
    validate_event,
    EventValidationError
)


router = APIRouter(tags=["Events"])


@router.post(
    "/events",
    status_code=200,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "event_id": {"type": "string"},
                            "type": {"type": "string"},
                            "charger_id": {"type": "string"},
                            "timestamp": {
                                "type": "string",
                                "format": "date-time"
                            },
                            "session_id": {"type": "string"},
                            "meter_wh": {"type": "integer"}
                        }
                    },
                    "example": {
                        "event_id": "E1",
                        "type": "heartbeat",
                        "charger_id": "C1",
                        "timestamp": "2026-11-02T06:00:00Z"
                    }
                }
            }
        }
    }
)
async def ingest_event(
    request: Request,
    store: EventStore = Depends(get_event_store)
):
    """Validate and ingest a single charger event."""

    try:
        data = await request.json()
    except (ValueError, UnicodeDecodeError) as error:
        raise HTTPException(
            status_code=400,
            detail="Invalid JSON body"
        ) from error

    try:
        event = validate_event(data)
    except EventValidationError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    if event is None:
        return {"status": "ignored"}

    inserted = store.add_event(event)

    if not inserted:
        return {"status": "duplicate"}

    return {"status": "accepted"}