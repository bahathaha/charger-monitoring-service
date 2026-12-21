from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.dependencies import get_event_store
from app.models import SessionStatus
from app.services.event_store import EventStore
from app.services.session_service import get_session_status, get_session_statuses


router = APIRouter(
    prefix="/sessions",
    tags=["Sessions"]
)


@router.get("")
def list_sessions(
    store: EventStore = Depends(get_event_store)
) -> dict[str, list[SessionStatus]]:
    """List all sessions by ID, with null energy when the start is missing."""
    return {"sessions": get_session_statuses(store)}


@router.get(
    "/{session_id}/energy",
    status_code=200,
    responses={
        404: {"description": "Unknown session"},
        409: {"description": "Session start is missing"}
    }
)
def session_energy(
    session_id: str,
    store: EventStore = Depends(get_event_store)
):
    """Return session energy in watt-hours using all ingested session events."""
    session = get_session_status(store, session_id)

    if session is None:
        return JSONResponse(status_code=404, content={"error": "unknown_session"})

    if session.status == "missing_start":
        return JSONResponse(status_code=409, content={"error": "missing_start"})

    return {
        "session_id": session.session_id,
        "charger_id": session.charger_id,
        "energy_wh": session.energy_wh,
        "status": session.status
    }
