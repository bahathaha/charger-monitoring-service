"""Check a populated API against independently calculated answers. Sends GETs only."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
from urllib.parse import quote

import httpx

from replay_events import DEFAULT_BASE_URL, TIMEOUT_SECONDS, load_events


def timestamp(value: str) -> datetime:
    instant = datetime.fromisoformat(value)
    if instant.utcoffset() is None:
        raise ValueError("Timestamp requires a UTC offset")
    return instant


def ordered_events(rows: list[dict]) -> list[dict]:
    """Keep the first valid occurrence of each ID, then sort by instant and ID."""
    unique = {}
    for row in rows:
        kind = row.get("type")
        if kind not in ("heartbeat", "session_start", "session_stop", "meter_value"):
            continue
        if not all(isinstance(row.get(k), str) for k in ("event_id", "charger_id", "timestamp")):
            continue
        if kind != "heartbeat":
            if not isinstance(row.get("session_id"), str) or type(row.get("meter_wh")) is not int:
                continue
        try:
            instant = timestamp(row["timestamp"]).astimezone(timezone.utc)
        except (ValueError, OverflowError):
            continue
        unique.setdefault(row["event_id"], dict(row, timestamp=instant))
    return sorted(unique.values(), key=lambda e: (e["timestamp"], e["event_id"]))


def expected_offline(events: list[dict], at: datetime) -> list[str]:
    known = set()
    online = set()
    for event in events:
        if event["timestamp"] > at:
            break
        known.add(event["charger_id"])
        if event["type"] == "heartbeat" and at - event["timestamp"] <= timedelta(seconds=300):
            online.add(event["charger_id"])
    return sorted(known - online)


def expected_session(events: list[dict]) -> tuple[int, dict]:
    """Use chronological first/last entries within one session."""
    starts = [e for e in events if e["type"] == "session_start"]
    if not starts:
        return 409, {"error": "missing_start"}
    start = starts[0]
    stops = [e for e in events if e["type"] == "session_stop"]
    meters = [e for e in events if e["type"] == "meter_value"]
    readings = stops or meters
    final = readings[-1] if readings else start
    return 200, {
        "session_id": start["session_id"],
        "charger_id": start["charger_id"],
        "status": "completed" if stops else "in_progress",
        "energy_wh": final["meter_wh"] - start["meter_wh"],
    }


def check(response: httpx.Response, code: int, expected: dict) -> bool:
    label = response.request.url
    try:
        actual = response.json()
    except ValueError:
        print(f"{label} returned HTTP {response.status_code} with invalid JSON", file=sys.stderr)
        return False

    if "at" in expected and isinstance(actual, dict) and isinstance(actual.get("at"), str):
        try:
            instant = timestamp(actual["at"])
            if instant.utcoffset() == timedelta(0):
                actual["at"] = instant.isoformat()
        except ValueError:
            pass

    if response.status_code == code and actual == expected:
        if "energy_wh" not in expected or type(actual["energy_wh"]) is int:
            return True
    print(f"{label} expected HTTP {code} {expected}, got HTTP {response.status_code} {actual}",
          file=sys.stderr)
    return False


def verify(client: httpx.Client, events: list[dict], queries: list[datetime]) -> bool:
    failures = 0
    for at in queries:
        expected = {
            "at": at.astimezone(timezone.utc).isoformat(),
            "offline": expected_offline(events, at),
        }
        response = client.get("/chargers/offline", params={"at": at.isoformat()})
        if check(response, 200, expected):
            print(f"Verified offline at {expected['at']}: {expected['offline']}")
        else:
            failures += 1

    sessions = defaultdict(list)
    for event in events:
        if event["type"] != "heartbeat":
            sessions[event["session_id"]].append(event)

    counts = Counter()
    totals = Counter()
    for session_id, group in sorted(sessions.items()):
        code, body = expected_session(group)
        path = f"/sessions/{quote(session_id, safe='')}/energy"
        if not check(client.get(path), code, body):
            failures += 1
            continue
        if code == 409:
            counts["missing_start"] += 1
        else:
            counts[body["status"]] += 1
            totals[body["status"]] += body["energy_wh"]

    print(f"Verified sessions: {sum(counts.values())} of {len(sessions)}")
    for status in ("completed", "in_progress"):
        print(f"{status}: {counts[status]} sessions, {totals[status]} Wh")
    print(f"missing_start: {counts['missing_start']}")
    print(f"Failed checks: {failures}")
    return failures == 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="Previously replayed JSON array")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--at", action="append", required=True,
                        help="ISO-8601 instant with offset, repeat for more snapshots")
    args = parser.parse_args()
    try:
        url = httpx.URL(args.base_url)
        if url.scheme not in ("http", "https") or not url.host or url.query or url.fragment:
            parser.error("Expected an HTTP(S) base URL without a query or fragment")
        queries = [timestamp(value) for value in args.at]
        events = ordered_events(load_events(args.file))
        if not events:
            parser.error("No valid supported events to verify")
    except (ValueError, OSError, httpx.InvalidURL) as error:
        parser.error(str(error))

    try:
        with httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS) as client:
            return 0 if verify(client, events, queries) else 1
    except (httpx.RequestError, httpx.InvalidURL, OverflowError) as error:
        print(f"Verification stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
