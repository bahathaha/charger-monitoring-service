import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import verify_results
    return verify_results


def event(key, time, charger, kind="heartbeat", session=None, wh=None):
    row = dict(event_id=key, timestamp=f"2026-01-01T{time}", charger_id=charger, type=kind)
    if session is not None:
        row.update(session_id=session, meter_wh=wh)
    return row


AT = "2026-01-01T15:40:00+05:30"
UTC = "2026-01-01T10:10:00Z"
START = event("start", "10:00:00Z", "C1", "session_start", "S1", 1000)
STOP = event("stop", "10:20:00Z", "C1", "session_stop", "S1", 1450)
COMPLETED = dict(session_id="S1", charger_id="C1", status="completed", energy_wh=450)


def test_snapshot_boundary_future_and_ignored_rows(verifier):
    rows = [
        event("future", "10:11:00Z", "C0"),
        event("old", "10:04:59.999999Z", "C3"),
        event("edge", "10:05:00Z", "C2"),
        event("late", "10:10:01Z", "C3"),
        event("ignored", "10:00:00Z", "C4", "other"),
        event("bad", "10:00:00", "C5"),
        dict(START, event_id="bool", charger_id="C6", meter_wh=True),
        START, START, {"type": "heartbeat"},
    ]
    ordered = verifier.ordered_events(rows)
    assert len(ordered) == 5
    assert verifier.expected_offline(ordered, verifier.timestamp(AT)) == ["C1", "C3"]


@pytest.mark.parametrize("rows, expected", [
    ([STOP], (409, {"error": "missing_start"})),
    ([START], (200, dict(COMPLETED, status="in_progress", energy_wh=0))),
    ([STOP, START, event("m", "10:21:00Z", "C1", "meter_value", "S1", 1800)],
     (200, COMPLETED)),
    ([START, event("m", "10:05:00Z", "C1", "meter_value", "S1", 950)],
     (200, dict(COMPLETED, status="in_progress", energy_wh=-50))),
    ([event("B", "15:35:00+05:30", "C1", "meter_value", "S1", 1120),
      event("A", "10:05:00Z", "C1", "meter_value", "S1", 1400), START],
     (200, dict(COMPLETED, status="in_progress", energy_wh=120))),
    ([dict(START, event_id="later", timestamp="2026-01-01T10:01:00Z", meter_wh=1200),
      STOP, START, dict(STOP, event_id="early", timestamp="2026-01-01T10:09:00Z", meter_wh=1300)],
     (200, COMPLETED)),
])
def test_session_expectations(verifier, rows, expected):
    assert verifier.expected_session(verifier.ordered_events(rows)) == expected


@pytest.fixture
def run_cli(verifier, monkeypatch, capsys):
    client_class = httpx.Client
    rows = [STOP, START, STOP,
            event("s2", "10:00:00Z", "C1", "session_start", "S2", 100),
            event("m2", "10:30:00Z", "C1", "meter_value", "S2", 125),
            event("s3", "10:15:00Z", "C2", "session_stop", "S3", 500)]

    def run(replace=None, at=AT):
        replies = {
            "/chargers/offline": httpx.Response(200, json={"at": UTC, "offline": ["C1"]}),
            "/sessions/S1/energy": httpx.Response(200, json=COMPLETED),
            "/sessions/S2/energy": httpx.Response(200, json=dict(
                session_id="S2", charger_id="C1", status="in_progress", energy_wh=25)),
            "/sessions/S3/energy": httpx.Response(409, json={"error": "missing_start"}),
        }
        replies.update(replace or {})
        seen = []

        def respond(request):
            assert request.method == "GET"
            if request.url.path == "/chargers/offline":
                assert request.url.params["at"] == at
            seen.append(request.url.path)
            reply = replies[request.url.path]
            if isinstance(reply, Exception):
                raise reply
            return reply

        def client(**kwargs):
            return client_class(transport=httpx.MockTransport(respond), **kwargs)

        monkeypatch.setattr(httpx, "Client", client)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "sample.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            monkeypatch.setattr(sys, "argv", ["verify_results.py", str(path), "--at", at])
            code = verifier.main()
        return code, seen, capsys.readouterr()

    return run


def test_cli_checks_all_sessions_and_excludes_missing_energy(run_cli):
    code, seen, output = run_cli()
    assert code == 0
    assert len(seen) == 4
    assert "Verified sessions: 3 of 3" in output.out
    assert "completed: 1 sessions, 450 Wh" in output.out
    assert "in_progress: 1 sessions, 25 Wh" in output.out
    assert "missing_start: 1" in output.out
    assert output.err == ""


@pytest.mark.parametrize("path, response", [
    ("/sessions/S1/energy", httpx.Response(200, json=dict(COMPLETED, energy_wh=451))),
    ("/sessions/S1/energy", httpx.Response(200, json=dict(COMPLETED, energy_wh=450.0))),
    ("/sessions/S1/energy", httpx.Response(200, json=dict(COMPLETED, status="in_progress"))),
    ("/sessions/S1/energy", httpx.Response(200, json=dict(COMPLETED, charger_id="C2"))),
    ("/sessions/S3/energy", httpx.Response(409, json={"detail": "missing_start"})),
    ("/sessions/S3/energy", httpx.Response(404, json={"error": "missing_start"})),
    ("/chargers/offline", httpx.Response(200, json={"at": UTC, "offline": []})),
    ("/chargers/offline", httpx.Response(200, json={"at": AT, "offline": ["C1"]})),
    ("/chargers/offline", httpx.Response(500, text="invalid JSON")),
])
def test_cli_reports_mismatch_and_continues(run_cli, path, response):
    code, seen, output = run_cli({path: response})
    assert code == 1
    assert len(seen) == 4
    assert path in output.err
    assert "Failed checks: 1" in output.out


def test_network_failure_returns_nonzero(run_cli):
    code, seen, output = run_cli({"/chargers/offline": httpx.ConnectError("offline")})
    assert code == 1
    assert len(seen) == 1
    assert "offline" in output.err


def test_naive_query_time_rejected(run_cli):
    with pytest.raises(SystemExit) as error:
        run_cli(at="2026-01-01T10:00:00")
    assert error.value.code == 2
