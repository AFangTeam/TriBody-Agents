# Telemetry, LAN Supervision & Inbox API (`TELEMETRY_API.md`)

TriBody uses a vendor-neutral local HTTP API, CLI, and zero-permission JSON drop-in inbox so you can wire **any** agent, IDE hook, or custom quota script into the Web App Cockpit and 3D Orbital Visualizer.

## Base URL & iPad / LAN Supervision

- **Default (localhost only)**: `http://127.0.0.1:8765`
- **LAN / iPad Supervision Mode**:
  ```bash
  bash scripts/start.sh --lan --read-only-lan
  ```
  `--lan` binds `0.0.0.0` so an iPad or secondary screen on the same Wi-Fi can open `http://<LAN-IP>:8765/` or `http://<LAN-IP>:8765/orbit`. Adding `--read-only-lan` allows remote browsers to monitor freely while rejecting write/config mutations (`HTTP 403`) from non-loopback clients.

## Views & PWA

| Path | Purpose |
|---|---|
| `/` | Full bilingual AI Cockpit Web App (SVG Quota Rings, 3D Orbit, Web-App Menu-Bar Dropdown `M`, Decisions, Active Tasks, Feeds, Usage Analytics, Role Setup) |
| `/orbit` | Standalone fullscreen 3D Orbital HUD + live quota sidebar (ideal for an iPad or secondary monitor) |
| `/widget` | Compact pop-out HUD replicating the menu-bar dropdown |
| `/manifest.webmanifest` | PWA manifest for Safari "Add to Dock", Chrome "Install App", and iPad "Add to Home Screen" |

## Automatic quota sync

On the local cockpit in live mode, choose **Enable auto-sync**. It starts immediately, persists across server restarts, pauses during demo mode and polls every 60 seconds after the last query finishes. A local JSON client can send `POST /api/quota-sync` with `{"enabled":true}` to enable or refresh and `{"enabled":false}` to stop. This control accepts only loopback hosts and same-origin browser requests. LAN dashboards can display the readings. Enable LAN access only for trusted devices.

For one refresh run `python -m tribody quota-sync --once`. Run `python -m tribody status --json` for the effective quotas and routing without launching CLIs. In `GET /api/state`, check `quota_sync.errors` for missing CLI, login, timeout, invalid or unavailable data. Each role in `quotas` has a source, last successful `synced_at`, reliability and any reported `windows`. Use `remaining_pct` directly, including zero. Null means unknown. The lowest remaining window drives decisions.

Set each role's `quota_source` in Setup or in `config.json`. Default `auto` follows the provider name. For custom provider names select the source explicitly.

| Source | Matches | Data |
|---|---|---|
| `agy_gemini` | Gemini, Antigravity | [Antigravity CLI](https://antigravity.google/docs/cli/commands/usage/) via `agy usage --json` |
| `agy_shared` | Claude, Antigravity Claude | Claude/GPT shared pool on the same Antigravity account |
| `codex` | Codex | [Codex app-server](https://developers.openai.com/codex/app-server/) via `account/rateLimits/read` |
| `claude_code` | Claude Code | [Claude Code status line](https://code.claude.com/docs/en/statusline) with subscription windows, configured separately below |
| `manual` | Other names | CLI, REST or inbox only |

The two CLI readers require working, signed-in commands on the server's PATH. They make usage requests through the tools, without sending prompts or reading transcripts. Session file counting via `collect` is independent. Automatic readings expire after at most five minutes or when any reported window resets. A failed refresh invalidates the previous automatic balance for that source. Manual entries live in a separate file and expire after six hours by default. A newer manual calibration takes precedence until the next successful sample. Stopping auto-sync clears the polled cache and returns to manual records. The independent Claude Code adapter is unaffected.

### Optional Claude Code status line

Select `claude_code` for the role. Pass the status line's JSON on stdin to `python "/absolute/path/to/TriBody-Agents/scripts/claude_statusline.py"` (on Windows, use your actual script path and Python launcher). Use this as a status line command or forward input from an existing status line. Preserve any existing customization. Set the same `TRIBODY_HOME` as the server when using a custom workspace. Only normalized five-hour and seven-day `rate_limits` fields are retained. These are subscription windows. An account that supplies no such fields has no automatic Claude Code reading. No token-based estimate is used.

## Zero-Permission JSON Drop-In Inbox (`data/inbox/`)

Any local script or agent hook can write a `.json` file into `data/inbox/` without needing HTTP requests or OS permissions. TriBody ingests and archives processed files into `data/inbox/processed/` automatically on poll.

Supported event objects (single JSON object or JSON array):

```json
[
  { "type": "quota", "role": "executor", "remaining_pct": 64.0, "burn_rate_pct_per_h": 7.5, "resets_at": "2026-12-09T14:00:00Z" },
  { "type": "session", "session_id": "S-01", "role": "executor", "label": "Run integration tests", "status": "running" },
  { "type": "dispatch", "source": "hub", "target": "executor", "kind": "dispatch", "status": "active", "summary": "Build CSV export + unit tests" },
  { "type": "task", "title": "Build CSV export", "owner": "executor", "stage": "execute", "progress": 65 },
  { "type": "decision", "question": "Ship dark mode as default?", "options": ["Yes", "No"], "recommended": "Yes" }
]
```

## REST Endpoints

### Read State
- `GET /api/health` — Server health, active mode (`demo_mode`), and `read_only_client` flag.
- `GET /api/state` — Complete cockpit snapshot (`config`, `quotas`, `routing`, `tasks`, `decisions`, `sessions`, `dispatches`, `gates`, `orbit`). Append `?demo=1` or `?demo=0` to preview without mutating mode.
- `GET /api/orbit` — Bounded 3D orbit projection (`nodes`, `satellites`, `links`, `events`).
- `GET /api/remote-info` — LAN supervision status, local IPv4 addresses, and iPad-ready URLs.
- `GET /api/tokens?days=7` — Daily stacked token series and role shares (`days` 1–90).
- `GET /api/config` — Current `data/config.json`.

### Push Telemetry & Actions
- `POST /api/quotas` — Update role quota (`role`, `remaining_pct`, `burn_rate_pct_per_h`, `window_label`, `resets_at`).
- `POST /api/sessions` — Register/update a running **Session Satellite** orbiting a planet.
- `POST /api/dispatches` — Light up a directed **Light-Stream Arc** between two planets (`dispatch`, `receipt`, `consult`).
- `POST /api/tasks` / `POST /api/tasks/update` — Create or update tasks (`status`, `stage`, `progress`, `rework_count`, `receipt_verified`).
- `POST /api/decisions` / `POST /api/decisions/resolve` — Queue or resolve human-in-the-loop choices.
- `POST /api/gates/reserve` — Idempotently reserve an Advisor gate slot (`event_id`, `gate`, `reason`).
- `POST /api/tokens` — Push daily token totals (`date`, `hub`, `executor`, `advisor`).
- `POST /api/demo/toggle` — Switch between synthetic Demo Mode and clean Live Mode (`{"enabled": true}`).

## CLI Equivalents

```bash
# Evaluate dynamic routing (supports --priority critical for high-stakes projects & --hook for SessionStart injection)
python3 -m tribody status --lang zh
python3 -m tribody status --priority critical --json
python3 -m tribody status --hook

# Dispatch a real Executor via configured template (dry-run by default; add --run --wait --verify-cmd to execute & verify)
python3 -m tribody dispatch --exec codex "Implement CSV exporter"
python3 -m tribody dispatch --exec codex --run --wait --workspace . --verify-cmd "python -m unittest discover -s tests" "Implement CSV exporter"

# Opt-in metadata-only local session collector (off by default; reads mtime/count only, zero transcript or path leaks)
python3 -m tribody collect --once --enable
python3 -m tribody collect --watch --enable --interval 15

# Reserve an Advisor gate slot (add --override for explicit critical-project consultations)
python3 -m tribody gate --event-id gate-001 --gate major_plan_fork --reason "Critical architecture review" --override

# Update observed quota (with optional reset timestamp)
python3 -m tribody quota executor --remaining 64.5 --burn 7.2 --window "5h window" --resets-at "2026-12-09T14:00:00Z"

# Spin up a 3D Session Satellite around Executor
python3 -m tribody session S-01 --role executor --label "Run test suite" --status running

# Emit a light-stream dispatch arc from Hub -> Executor
python3 -m tribody dispatch --from hub --to executor --kind dispatch "Build CSV exporter"

# Reserve an Advisor gate slot
python3 -m tribody gate --event-id gate-001 --gate visual_or_tone --reason "Approve color contrast"

# Create & verify a deterministic SHA-256 work receipt
python3 -m tribody verify create --workspace . --task-id T-01 --out data/receipt-T01.json --command "python3 -m unittest discover -s tests"
python3 -m tribody verify check data/receipt-T01.json
```
