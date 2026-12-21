# Charger Monitoring Service

A FastAPI service for ingesting charger events, checking charger availability at a point in time, and calculating session energy. A read-only React dashboard shows historical charger status and energy from all ingested sessions.

## Setup and run

Tested on Windows with PowerShell, Python 3.15.3, Node.js 24.24.0 and npm 11.21.3. Run the following from the project root. Python and Node.js must be on PATH.

```powershell
python -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm --prefix frontend ci
```

If `python --version` opens the Microsoft Store or fails, use the full path to your installed Python executable for the first command. An existing `backend/.venv` can be reused.

Start the API and frontend in **separate terminals** from the root.

```powershell
.\backend\.venv\Scripts\python.exe backend/main.py
```

```powershell
npm --prefix frontend start
```

Open the [dashboard](http://localhost:3000) or [API docs](http://127.0.0.1:8000/docs). The server runs with one worker and keeps events in memory. Restarting it clears all data. No database setup or dataset is required to start either app.

For custom ports, set the same `FRONTEND_PORT` in both terminals before starting. Set `PORT` in the backend terminal and `API_URL` in the frontend terminal. For example, use `FRONTEND_PORT=3187`, `PORT=9081`, and `API_URL=http://127.0.0.1:9081`. In PowerShell, set a value with syntax such as `$env:FRONTEND_PORT = '3187'`. The frontend defaults to `http://localhost:8000` and the API allows GET preflights from the configured local frontend origins. CORS controls browser access. The API has no authentication and is intended for local use.

## API

| Endpoint | Behavior |
|---|---|
| `GET /health` | Confirms the API is running |
| `POST /events` | Ingests one event object and returns `accepted`, `duplicate`, or `ignored`. Malformed supported events return HTTP 400. |
| `GET /chargers/offline?at=...` | Lists offline charger IDs in lexical order. Missing or invalid `at` returns HTTP 400. |
| `GET /sessions/{session_id}/energy` | Returns energy in integer Wh. Missing start returns HTTP 409 with `{"error":"missing_start"}`. Unknown session returns HTTP 404 with `{"error":"unknown_session"}`. |
| `GET /chargers?at=...` | Lists sorted charger statuses, first-seen times and last heartbeats. Omit `at` to use the latest stored event instant. An empty store with no `at` returns `{"at":null,"chargers":[]}`. |
| `GET /sessions` | Lists sessions in lexical order with `null` energy when the start is missing. |

Use timezone-aware ISO 8601 values for `at`. For offsets containing `+`, pass the value through your client's query-parameter encoder. The API returns UTC timestamps.

## Tests and dataset verification

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -m pytest -q
Pop-Location
npm --prefix frontend run build
```

To repeat dataset verification, supply the assignment dataset locally, start a fresh API, then run these commands from the project root. Enter the reference timestamp from the assignment when prompted.

```powershell
$dataset = '.\charger_events.json'
$referenceAt = Read-Host 'Reference timestamp (ISO 8601 with UTC offset)'
.\backend\.venv\Scripts\python.exe scripts/replay_events.py $dataset
.\backend\.venv\Scripts\python.exe scripts/verify_results.py $dataset --at $referenceAt
```

Both scripts support `--base-url` for a custom API address. The replay sends one POST per event in file order and reports ingestion counts. The verifier independently calculates expected results and checks session and offline responses over HTTP. Check both outputs. For example, a missing online charger can leave an offline-only response unchanged.

| Check | Verified result |
|---|---|
| Backend regression | 315 passed, with one existing Starlette TestClient deprecation warning |
| First dataset replay | 9,094 requests, 8,748 accepted, 338 duplicates, 5 ignored, 3 HTTP 400 responses |
| Queries | 30 chargers and 92 sessions. All 92 session responses and the reference offline result matched. |
| Session totals | 65 completed (372,411 Wh), 25 in progress (79,334 Wh), 2 missing starts |
| Duplicate replay on the same API | Zero newly accepted events, 9,086 duplicates and zero changes across 93 compared responses |
| Reversed and seeded shuffled replays | Fresh servers produced identical results for 92 sessions and 20 historical snapshots per run |
| Frontend | Production build passed. Live Edge checks covered all views and widths from 320 to 1366 px. Tables scroll within their panels on narrow screens. |

## Design and assumptions

- Routes handle HTTP and validation errors. The validator normalizes timestamps and checks required types, including rejecting booleans for meter readings. Unsupported string event types are ignored. Batch ingestion is outside the implemented API.
- The in-memory store indexes immutable events by event ID, charger and session. Duplicate lookup and insertion are average O(1). A lock protects writes and snapshot copies. Queries calculate from copies after releasing the lock. The trade-off is memory for copied references and loss of data on restart. Multiple workers would have separate stores.
- Historical charger status uses eligible events at or before the query instant. A charger with no eligible heartbeat is offline. A heartbeat exactly 300 seconds old still counts as online. A listing over N events and C chargers takes O(N + C log C) time and O(N + C) temporary space.
- Session energy uses a cumulative meter difference. The service selects the earliest start and latest stop, or the latest meter reading if no stop exists. Equal timestamps use lexical event IDs, smallest for earliest and largest for latest. Missing starts yield unknown energy. Negative differences and readings from inconsistent charger IDs can occur with anomalous data. The service preserves the raw difference and uses the selected start's charger ID when a start exists.
- A single session lookup takes O(k) time and O(k) extra references for its snapshot. Listing S sessions across M session events takes O(M + S log S) time and O(M + S) extra space.
- Individual energy lookup assumes a nonempty session ID that fits one URL path segment. Empty and slash-containing IDs are accepted during ingestion and may appear in the session listing, but the individual route cannot retrieve them.
- The frontend requests data over HTTP, distinguishes historical charger status from session totals, and sums integer Wh before converting dashboard totals to kWh. Refresh reads current server state.
