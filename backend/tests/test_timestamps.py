import pytest
from datetime import timezone

from app.utils.timestamps import parse_timestamp, format_timestamp

def test_parse_utc_timestamp():
    result = parse_timestamp("2026-11-02T06:00:00Z")

    assert result.hour == 6
    assert result.tzinfo == timezone.utc

def test_timezone_normalization():
    utc = parse_timestamp("2026-11-02T06:00:00Z")
    ist = parse_timestamp("2026-11-02T11:30:00+05:30")

    assert utc == ist

def test_millisecond_precision():
    result = parse_timestamp("2026-11-02T06:00:00.123Z")

    assert result.microsecond == 123000

def test_invalid_timestamp():
    with pytest.raises(ValueError):
        parse_timestamp("invalid-date")

def test_missing_timezone():
    with pytest.raises(ValueError):
        parse_timestamp("2026-11-02T06:00:00")


def test_invalid_input_type():
    with pytest.raises(ValueError):
        parse_timestamp(12345)

def test_format_timestamp():
    timestamp = parse_timestamp("2026-11-02T11:30:00+05:30")

    assert format_timestamp(timestamp) == "2026-11-02T06:00:00Z"

def test_chronological_comparison():
    first = parse_timestamp("2026-11-02T11:30:00+05:30")
    second = parse_timestamp("2026-11-02T06:01:00Z")

    assert first < second