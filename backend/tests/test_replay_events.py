import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import pytest


@pytest.fixture
def run_cli(monkeypatch, capsys):
    # The backend test command runs one directory below the scripts folder.
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "scripts"))
    import replay_events

    client_class = httpx.Client

    def run(events, replies=(), base_url="http://example.test:9000"):
        if events is not None:
            text = events if isinstance(events, str) else json.dumps(events)
            source.write_text(text, encoding="utf-8")
        sent = []

        def respond(request):
            assert request.method == "POST"
            assert str(request.url) == f"{base_url}/events"
            sent.append(json.loads(request.content))
            reply = replies[len(sent) - 1]
            if isinstance(reply, Exception):
                raise reply
            return reply

        def mock_client(**kwargs):
            return client_class(transport=httpx.MockTransport(respond), **kwargs)

        monkeypatch.setattr(httpx, "Client", mock_client)
        monkeypatch.setattr(sys, "argv", [
            "replay_events.py", str(source), "--base-url", base_url
        ])
        try:
            code = replay_events.main()
        except SystemExit as error:
            code = error.code
        return code, sent, capsys.readouterr()

    with TemporaryDirectory() as directory:
        source = Path(directory) / "input.json"
        yield run


def test_replay_preserves_arrival_order_and_counts_all_outcomes(run_cli):
    heartbeat = {
        "type": "heartbeat", "event_id": "E1", "charger_id": "C1",
        "timestamp": "2026-01-01T10:00:00Z",
    }
    events = [
        heartbeat, heartbeat, {"type": "heartbeat"}, {"type": "unsupported"},
        dict(heartbeat, event_id="E2", timestamp="2026-01-01T09:00:00Z"),
    ]
    code, sent, output = run_cli(events, [
        httpx.Response(200, json={"status": "accepted"}),
        httpx.Response(200, json={"status": "duplicate"}),
        httpx.Response(400, json={"detail": "Missing field"}),
        httpx.Response(200, json={"status": "ignored"}),
        httpx.Response(201, json={"status": "accepted"}),
    ])
    assert code == 0
    assert sent == events
    assert output.err == ""
    assert output.out.splitlines() == [
        "Requests attempted: 5 of 5", "HTTP 2xx: 4", "Accepted: 2",
        "Duplicate: 1", "Ignored: 1", "Rejected (HTTP 400): 1",
        "Unexpected responses: 0", "Network errors: 0",
    ]


def test_empty_array_sends_nothing(run_cli):
    code, sent, output = run_cli([])
    assert code == 0
    assert sent == []
    assert "Requests attempted: 0 of 0" in output.out


@pytest.mark.parametrize("source", [None, "[", "{}", '[{}, 42]'],
                         ids=["missing-file", "invalid-json", "object", "non-object-item"])
def test_bad_input_fails_before_posting(run_cli, source):
    code, sent, output = run_cli(source)
    assert code == 2
    assert sent == []
    assert "error:" in output.err


@pytest.mark.parametrize("url", ["localhost", "ftp://example.test", "http://example.test?q=1"])
def test_invalid_base_url(run_cli, url):
    code, sent, output = run_cli([{}], base_url=url)
    assert code == 2
    assert sent == []
    assert "base URL" in output.err


@pytest.mark.parametrize("reply", [
    httpx.Response(500),
    httpx.Response(422),
    httpx.Response(200, text="invalid JSON"),
    httpx.Response(200, json={"status": "unknown"}),
    httpx.Response(200, json=[]),
], ids=["server-error", "validation-error", "invalid-json", "unknown-status", "array"])
def test_unexpected_response_reports_failure_and_continues(run_cli, reply):
    events = [{"event_id": "first"}, {"event_id": "second"}]
    code, sent, output = run_cli(events, [
        reply, httpx.Response(200, json={"status": "ignored"})
    ])
    assert code == 1
    assert sent == events
    assert "Unexpected responses: 1" in output.out
    assert "Ignored: 1" in output.out
    assert "Event 1:" in output.err


@pytest.mark.parametrize("error", [httpx.ReadTimeout, httpx.ConnectError])
def test_network_failure_stops_without_retrying(run_cli, error):
    events = [{"event_id": str(i)} for i in range(3)]
    code, sent, output = run_cli(events, [
        httpx.Response(200, json={"status": "accepted"}), error("failed")
    ])
    assert code == 1
    assert sent == events[:2]
    assert "Requests attempted: 2 of 3" in output.out
    assert "Accepted: 1" in output.out
    assert "Network errors: 1" in output.out
    assert f"Stopped at event 2: {error.__name__}" in output.err
