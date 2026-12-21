"""Replay a JSON array against a running charger monitoring API in file order."""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import httpx


DEFAULT_BASE_URL = "http://127.0.0.1:8000"
TIMEOUT_SECONDS = 10
SUCCESS_STATUSES = ("accepted", "duplicate", "ignored")


def load_events(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig") as source:
        events = json.load(source)

    if not isinstance(events, list):
        raise ValueError("Expected a JSON array of events")
    for index, event in enumerate(events, start=1):
        if not isinstance(event, dict):
            raise ValueError(f"Event {index} must be a JSON object")
    return events


def classify_response(response: httpx.Response) -> str:
    if response.status_code == 400:
        return "rejected"
    if response.is_success:
        try:
            body = response.json()
        except ValueError:
            return "unexpected"
        if isinstance(body, dict) and body.get("status") in SUCCESS_STATUSES:
            return body["status"]
    return "unexpected"


def replay_events(client: httpx.Client, events: list[dict]) -> Counter[str]:
    counts = Counter()
    for index, event in enumerate(events, start=1):
        try:
            response = client.post("/events", json=event)
        except httpx.RequestError as error:
            # A timed-out POST may already have reached the server.
            counts["network_errors"] += 1
            print(f"Stopped at event {index}: {type(error).__name__}", file=sys.stderr)
            break

        if response.is_success:
            counts["2xx"] += 1
        outcome = classify_response(response)
        counts[outcome] += 1
        if outcome == "unexpected":
            print(
                f"Event {index}: unexpected response (HTTP {response.status_code})",
                file=sys.stderr,
            )
    return counts


def print_summary(counts: Counter[str], total: int) -> None:
    outcomes = (*SUCCESS_STATUSES, "rejected", "unexpected", "network_errors")
    attempted = sum(counts[key] for key in outcomes)
    print(f"Requests attempted: {attempted} of {total}")
    print(f"HTTP 2xx: {counts['2xx']}")
    for status in SUCCESS_STATUSES:
        print(f"{status.capitalize()}: {counts[status]}")
    print(f"Rejected (HTTP 400): {counts['rejected']}")
    print(f"Unexpected responses: {counts['unexpected']}")
    print(f"Network errors: {counts['network_errors']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, help="JSON file containing an array of events")
    parser.add_argument(
        "--base-url", default=DEFAULT_BASE_URL, help="API base URL (default: %(default)s)"
    )
    args = parser.parse_args()

    try:
        url = httpx.URL(args.base_url)
        if url.scheme not in ("http", "https") or not url.host or url.query or url.fragment:
            parser.error("Expected an HTTP(S) base URL without a query or fragment")
        events = load_events(args.file)
    except (OSError, ValueError, httpx.InvalidURL) as error:
        parser.error(str(error))

    with httpx.Client(base_url=url, timeout=TIMEOUT_SECONDS) as client:
        counts = replay_events(client, events)
    print_summary(counts, len(events))
    if counts["unexpected"] or counts["network_errors"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
