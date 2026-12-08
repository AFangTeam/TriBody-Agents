# Telemetry & Integration API (`TELEMETRY_API.md`)

TriBody uses a clean, vendor-neutral local HTTP API and CLI so you can wire **any** agent, IDE hook, or custom quota script into the Cockpit and 3D Orbital Visualizer.

## Base URL

By default the server binds to loopback only: `http://127.0.0.1:8765`.

## Views

| Path | Purpose |
|---|---|
| `/` | Full bilingual AI Cockpit (Quotas, 3D Orbit, Decisions, Tasks, Feeds, Usage Analytics, Role Setup) |
| `/orbit` | Standalone fullscreen 3D Orbital HUD + live quota sidebar (ideal for a secondary monitor) |
| `/widget` | Compact floating HUD widget with 3-body percentages and routing tier |

## REST Endpoints

### Read State
- `GET /api/health` — Server health & active mode (`demo_mode`).
- `GET /api/state` — Complete cockpit snapshot (`config`, `quotas`, `routing`, `tasks`, `decisions`, `sessions`, `dispatches`, `gates`, `orbit`). Append `?demo=1` or `?demo=0` to preview without mutating mode.
- `GET /api/orbit` — Bounded 3D orbit projection (`nodes`, `satellites`, `links`, `events`).
- `GET /api/tokens?days=7` — Daily stacked token series and role shares (`days` 1–90).
- `GET /api/config` — Current `data/config.json`.

### Push Telemetry & Actions
- `POST /api/quotas` — Update a role's quota:
  ```json
  { "role": "executor", "remaining_pct": 62.5, "burn_rate_pct_per_h": 7.2, "window_label": "5h window", "source": "adapter" }
  ```
- `POST /api/sessions` — Register/update a running **Session Satellite** orbiting a planet:
  ```json
  { "session_id": "S-101", "role": "executor", "label": "Refactor auth tests", "status": "running", "task_id": "T-ABC123" }
  ```
- `POST /api/dispatches` — Light up a directed **Light-Stream Arc** between two planets:
  ```json
  { "source": "hub", "target": "executor", "kind": "dispatch", "status": "active", "summary": "Implement parser + unit tests", "task_id": "T-ABC123" }
  ```
- `POST /api/tasks` / `POST /api/tasks/update` — Create or transition tasks (`in_progress`, `review`, `done`, `blocked`).
- `POST /api/decisions` / `POST /api/decisions/resolve` — Queue or resolve human-in-the-loop choices.
- `POST /api/gates/reserve` — Idempotently reserve an Advisor gate slot (`event_id`, `gate`, `reason`). Returns `409` if duplicate, exhausted, or circuit-broken.
- `POST /api/tokens` — Push daily token totals (`date`, `hub`, `executor`, `advisor`).
- `POST /api/demo/toggle` — Switch between synthetic Demo Mode and clean Live Mode (`{"enabled": true}`).

## CLI Equivalents

Every telemetry action is also available from the terminal or Agent hooks:

```bash
# Evaluate dynamic routing (supports --hook for SessionStart hook injection)
python3 -m tribody status --lang en
python3 -m tribody status --hook

# Update observed quota
python3 -m tribody quota executor --remaining 64.5 --burn 7.2 --window "5h window"

# Light up a session satellite around Executor
python3 -m tribody session S-01 --role executor --label "Run test suite" --status running

# Emit a light-stream dispatch arc from Hub -> Executor
python3 -m tribody dispatch --from hub --to executor --kind dispatch "Build CSV exporter"

# Reserve an Advisor gate slot
python3 -m tribody gate --event-id gate-001 --gate visual_or_tone --reason "Approve color contrast"

# Create & verify a deterministic SHA-256 work receipt
python3 -m tribody verify create --workspace . --task-id T-01 --out data/receipt-T01.json --command "python3 -m unittest discover -s tests"
python3 -m tribody verify check data/receipt-T01.json
```
