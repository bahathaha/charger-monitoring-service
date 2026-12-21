from datetime import datetime, timezone

def parse_timestamp(value: str) -> datetime:
    """Parse an ISO-8601 timestamp and normalize it to UTC."""

    if not isinstance(value, str):
        raise ValueError("Timestamp must be a string")

    if value.endswith("Z"):
        value = value[:-1] + "+00:00"

    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        raise ValueError("Invalid ISO-8601 timestamp format")

    if timestamp.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information")

    return timestamp.astimezone(timezone.utc)

def format_timestamp(timestamp: datetime) -> str:
    """Convert a timezone-aware datetime into a UTC ISO-8601 string."""

    if timestamp.utcoffset() is None:
        raise ValueError("Timestamp must incllude a timezone")

    return timestamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")