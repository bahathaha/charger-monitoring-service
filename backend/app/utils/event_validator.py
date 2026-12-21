from app.models import Event
from app.utils.timestamps import parse_timestamp

SUPPORTED_EVENT_TYPES = frozenset({
    "heartbeat",
    "session_start",
    "meter_value",
    "session_stop"
})

SESSION_EVENT_TYPES = frozenset({
    "session_start",
    "meter_value",
    "session_stop"
})

COMMON_REQUIRED_FIELDS = {
    "event_id": str,
    "charger_id": str,
    "timestamp": str
}

SESSION_REQUIRED_FIELDS = {
    "session_id": str,
    "meter_wh": int
}

class EventValidationError(ValueError):
    """Raised when an incoming event is malformed."""
    pass

def validate_required_fields(
    data: dict,
    required_fields: dict
) -> None:

    for field, expected_type in required_fields.items():

        if field not in data:
            raise EventValidationError(
                f"Missing required field: {field}"
            )

        if type(data[field]) is not expected_type:
            raise EventValidationError(
                f"Field '{field}' must be of type "
                f"{expected_type.__name__}"
            )

def validate_event(data: object) -> Event | None:
    """Validate incoming data and construct an Event."""

    if not isinstance(data, dict):
        raise EventValidationError(
            "Event must be a JSON object"
        )

    validate_required_fields(data, {"type": str})

    event_type = data["type"]

    if event_type not in SUPPORTED_EVENT_TYPES:
        return None

    validate_required_fields(data, COMMON_REQUIRED_FIELDS)

    session_id = None
    meter_wh = None

    if event_type in SESSION_EVENT_TYPES:

        validate_required_fields(data, SESSION_REQUIRED_FIELDS)

        session_id = data["session_id"]
        meter_wh = data["meter_wh"]

    try:
        timestamp = parse_timestamp(data["timestamp"])
    except (ValueError, OverflowError) as error:
        raise EventValidationError(str(error)) from error

    return Event(
        event_id=data["event_id"],
        type=event_type,
        charger_id=data["charger_id"],
        timestamp=timestamp,
        session_id=session_id,
        meter_wh=meter_wh
    )