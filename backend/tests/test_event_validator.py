import pytest
from datetime import timezone

from app.models import Event
from app.utils.event_validator import (
    validate_event,
    EventValidationError
)

#Reusable test data
def heartbeat_data():
    return {
        "event_id": "E1",
        "type": "heartbeat",
        "charger_id": "C1",
        "timestamp": "2026-11-02T06:00:00Z"
    }

def session_data(event_type="session_start"):
    return {
        "event_id": "E2",
        "type": event_type,
        "charger_id": "C1",
        "timestamp": "2026-11-02T06:00:00Z",
        "session_id": "S1",
        "meter_wh": 1000
    }

#Valid event tests
def test_valid_heartbeat():
    event = validate_event(heartbeat_data())

    assert isinstance(event, Event)
    assert event.event_id == "E1"
    assert event.type == "heartbeat"
    assert event.charger_id == "C1"
    assert event.session_id is None
    assert event.meter_wh is None

@pytest.mark.parametrize("event_type", [
    "session_start",
    "meter_value",
    "session_stop"
])
def test_valid_session_events(event_type):
    event = validate_event(session_data(event_type))

    assert isinstance(event, Event)
    assert event.type == event_type
    assert event.session_id == "S1"
    assert event.meter_wh == 1000

def test_timestamp_normalization():
    data = heartbeat_data()
    data["timestamp"] = "2026-11-02T11:30:00+05:30"

    event = validate_event(data)

    assert event.timestamp.hour == 6
    assert event.timestamp.minute == 0
    assert event.timestamp.tzinfo == timezone.utc

#Missing required fields
@pytest.mark.parametrize("field", [
    "event_id",
    "type",
    "charger_id",
    "timestamp"
])
def test_missing_common_fields(field):
    data = heartbeat_data()
    del data[field]

    with pytest.raises(EventValidationError):
        validate_event(data)

@pytest.mark.parametrize("field", [
    "session_id",
    "meter_wh"
])
def test_missing_session_fields(field):
    data = session_data()
    del data[field]

    with pytest.raises(EventValidationError):
        validate_event(data)

#Incorrect data types
@pytest.mark.parametrize("field, value", [
    ("event_id", 123),
    ("type", 123),
    ("charger_id", None),
    ("timestamp", 12345)
])
def test_invalid_common_field_types(field, value):
    data = heartbeat_data()
    data[field] = value

    with pytest.raises(EventValidationError):
        validate_event(data)


@pytest.mark.parametrize("field, value", [
    ("session_id", 123),
    ("meter_wh", "1000"),
    ("meter_wh", 1000.5),
    ("meter_wh", True),
    ("meter_wh", None)
])
def test_invalid_session_field_types(field, value):
    data = session_data()
    data[field] = value

    with pytest.raises(EventValidationError):
        validate_event(data)

#Unknown event types
@pytest.mark.parametrize("event_type", [
    "firmware_update",
    "temperature_reading",
    "diagnostic"
])
def test_unknown_event_types(event_type):
    data = {
        "type": event_type
    }

    assert validate_event(data) is None

def test_unknown_event_with_invalid_fields():
    data = {
        "type": "firmware_update",
        "timestamp": "invalid",
        "charger_id": None
    }

    assert validate_event(data) is None

#Invalid timestamps and input structures
@pytest.mark.parametrize("timestamp", [
    "invalid-date",
    "2026-11-02T06:00:00",
    "2026-13-02T06:00:00Z"
])
def test_invalid_timestamps(timestamp):
    data = heartbeat_data()
    data["timestamp"] = timestamp

    with pytest.raises(EventValidationError):
        validate_event(data)


@pytest.mark.parametrize("data", [
    None,
    [],
    "heartbeat",
    123,
    True
])
def test_non_object_input(data):
    with pytest.raises(EventValidationError):
        validate_event(data)

#Business requirement edge cases
def test_additional_fields_ignored():
    data = heartbeat_data()
    data["temperature"] = 35
    data["firmware_version"] = "1.0.0"

    event = validate_event(data)

    assert isinstance(event, Event)
    assert not hasattr(event, "temperature")


def test_unregistered_charger():
    data = heartbeat_data()
    data["charger_id"] = "NEW-CHARGER"

    event = validate_event(data)

    assert event.charger_id == "NEW-CHARGER"


def test_session_stop_without_start():
    event = validate_event(session_data("session_stop"))

    assert event.type == "session_stop"
    assert event.session_id == "S1"


def test_zero_meter_reading():
    data = session_data()
    data["meter_wh"] = 0

    event = validate_event(data)

    assert event.meter_wh == 0


def test_heartbeat_ignores_session_fields():
    data = heartbeat_data()
    data["session_id"] = "S1"
    data["meter_wh"] = 1000

    event = validate_event(data)

    assert event.session_id is None
    assert event.meter_wh is None


def test_empty_event_id():
    data = heartbeat_data()
    data["event_id"] = ""

    event = validate_event(data)

    assert event.event_id == ""


def test_negative_meter_reading():
    data = session_data()
    data["meter_wh"] = -1000

    event = validate_event(data)

    assert event.meter_wh == -1000