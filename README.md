<p align="center">
  <img src="assets/tribody-icon.png" alt="TriBody icon" width="112" height="112">
</p>

<h1 align="center">TriBody</h1>

<p align="center">
  English · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <strong>A three-body multi-agent orchestration cockpit and 3D orbital telemetry visualizer.</strong><br>
  Watch your agents orbit, pulse, pass tasks along light streams, spin up session satellites, and burn quota—all on one clean local HUD.
</p>

---

## Watch TriBody in Action

> **Video walkthrough coming soon** (companion episode by **AFang EricFang**, Chinese audio).
>
> **Reserved Video Title:** `TBD — My Three-Body AI Agent System`
> **Reserved Links:** YouTube *(coming soon)* · Bilibili *(coming soon)*
>
> *Maintainer drop-in slot: place the cover at `assets/video/cover.jpg` (or use the YouTube thumbnail URL) and uncomment the block below once published. See [assets/video/README.md](assets/video/README.md).*

<!--
[![VIDEO_TITLE_HERE (Chinese audio)](assets/video/cover.jpg)](https://www.youtube.com/watch?v=YOUTUBE_VIDEO_ID)

[Watch on YouTube](https://www.youtube.com/watch?v=YOUTUBE_VIDEO_ID) · [Watch on Bilibili · 阿方EricFang](https://www.bilibili.com/video/BILIBILI_BV_ID/)

By AFang EricFang. Video language: Chinese.
-->

---

## Why TriBody?

Running multiple AI models side by side usually creates two headaches: you burn through your most expensive model's quota on routine chores, and you lose track of which agent is actually doing what.

**TriBody** organizes your AI stack into three clear roles—**Hub**, **Executor**, and **Advisor**—and gives you two things in one lightweight, zero-dependency local tool:

1. **An Interactive 3D Orbital Visualizer (`/orbit`)**
   - **Three planetary spheres** orbit smoothly on a 3D canvas (customizable names, providers, and colors; default palette: cobalt-violet Hub, emerald Executor, warm-amber Advisor).
   - **Activity pulses**: as soon as an agent starts working, its planet lights up with pulsing rings and a breathing halo.
   - **Light-stream handoffs**: when the Hub dispatches work to the Executor, receives a receipt back, or consults the Advisor, a luminous Bezier light stream connects the two spheres—so you can tell who is passing the baton at a glance.
   - **3D Session Satellites**: active concurrent sessions orbit around their parent planet as glowing micro-satellites. Click any planet to inspect its active sessions, remaining quota, burn rate, and ETA.
   - **Built for a secondary monitor**: open `/orbit` full-screen on a side screen or tablet, or `/widget` as a compact corner HUD.

2. **A Bilingual AI Cockpit & Orchestration Engine (`/`)**
   - **Dynamic Budget-Aware Routing**: evaluates live quota percentages and recommends when to stay in standard 3-track routing, shift to thin-hub mode, enter executor recovery, or trip the scarce-advisor circuit breaker.
   - **Scarce Advisor 3-Gate Ledger**: protects your highest-cost model with an idempotent, rolling 5-hour gate budget (`visual_or_tone`, `major_plan_fork`, `rework_arbitration`).
   - **Human-in-the-Loop Decisions & Task Board**: queue pending choices, filter tasks by role, track dispatch/receipt feeds, and review token share + daily stacked usage charts.
   - **Deterministic SHA-256 Receipts**: verify worktree integrity before and after running allowlisted test commands (`python3 -m tribody verify`).
   - **Instant Demo Mode**: explore the full 3D orbital animation, satellites, handoff streams, and analytics immediately without writing to your live workspace.
   - **Bilingual UI (`EN` / `中文`) & Dark/Light Themes**: English by default, one-click switch to Simplified Chinese.

---

## Get Started With Your Agent (Interview-First)

TriBody intentionally removes the author's personal habits and private paths. **Before your Agent configures anything**, it will interview you about *your own* workflow, analyze it against the five universal TriBody principles, and tailor the setup to the tools you actually use.

Give this repository URL and prompt to your coding agent (Antigravity, Claude Code, Codex, Cursor, or any agent with terminal access):

> Install https://github.com/AFangTeam/TriBody on this machine. Read README.md, docs/AGENT_START.md, and docs/WORKFLOW_INTERVIEW.md first.
>
> IMPORTANT: Do NOT write my configuration or agent rules yet. Start with Phase 1 (Workflow Discovery Interview): ask me about the AI models/tools I actually use, my daily work types, my quota or context pain points, and what actions require my approval. Then analyze my answers using the five TriBody orchestration principles, propose a tailored setup, and only after I confirm, generate my local config, launch the Cockpit + 3D Orbit visualizer, and run scripts/verify_setup.py.

Included onboarding references:
- [Agent onboarding protocol](docs/AGENT_START.md)
- [Workflow discovery interview & mapping rubric](docs/WORKFLOW_INTERVIEW.md)
- [Five universal TriBody principles](docs/ARCHITECTURE.md)
- [Reusable Agent skill](.agents/skills/tribody-setup/SKILL.md)

---

## Manual Quickstart (Zero External Dependencies)

Requires **Python 3.10+** only (pure Python standard library + zero-build browser Canvas/SVG). Works on macOS, Linux, and Windows.

### macOS / Linux

```bash
git clone https://github.com/AFangTeam/TriBody.git
cd TriBody
bash scripts/setup.sh

# Preview immediately with live-animated 3D Demo telemetry
bash scripts/start.sh --demo

# Or start with a clean live workspace
bash scripts/start.sh
```

### Windows (PowerShell)

```powershell
git clone https://github.com/AFangTeam/TriBody.git
cd TriBody
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Demo
```

Open in your browser:
- **Full AI Cockpit:** <http://127.0.0.1:8765/>
- **Fullscreen 3D Orbit HUD (secondary monitor):** <http://127.0.0.1:8765/orbit>
- **Compact Floating Widget:** <http://127.0.0.1:8765/widget>

---

## First Verifiable Starter Task

With the server running in Live Mode (`bash scripts/start.sh`), run these four commands from another terminal and watch the 3D Orbit respond in real time:

```bash
# 1. Push sample quota telemetry
python3 -m tribody quota hub --remaining 82 --burn 4.5 --window "7d window"
python3 -m tribody quota executor --remaining 66 --burn 8.0 --window "5h window"
python3 -m tribody quota advisor --remaining 58 --burn 1.5 --window "5h window"

# 2. Check dynamic routing recommendation
python3 -m tribody status

# 3. Spin up a 3D Session Satellite around Executor
python3 -m tribody session S-01 --role executor --label "Run test suite" --status running

# 4. Light up a live Dispatch light stream from Hub -> Executor
python3 -m tribody dispatch --from hub --to executor --kind dispatch "Implement CSV export + tests"
```

Expected result:
- `python3 -m tribody status` prints the active routing tier and `Advisor gates left: 3/3 (5h).`
- In <http://127.0.0.1:8765/orbit>, **Executor** gains an orbiting glowing satellite, and a blue light-stream arc flows from **Hub** to **Executor**.

See [docs/TELEMETRY_API.md](docs/TELEMETRY_API.md) for the complete REST API, SessionStart hook integration (`--hook`), and deterministic SHA-256 verification CLI.

---

## Capability & Verification Boundary

| Area | Status | Notes |
|---|---|---|
| Local Python 3.10+ server, CLI, routing & gate ledger | Built & tested | Verified via `python3 -m unittest discover -s tests` and `scripts/verify_setup.py`. |
| 3D Orbital Visualizer, Session Satellites, Bilingual Cockpit & Demo Mode | Built & tested | Pure HTML/CSS/Canvas/SVG with zero CDN dependencies; English default + Simplified Chinese toggle. |
| Deterministic SHA-256 receipt verification | Built & tested | Verifies workspace snapshot hash before and after allowlisted test commands. |
| Privacy & personal-rule isolation | Audited | Automated check via `python3 scripts/privacy_audit.py`; runtime `data/` is gitignored. |
| Vendor-specific quota auto-scrapers & desktop wrappers | Not bundled | Intentionally decoupled so you never rely on private local paths or undocumented vendor internals. Wire your own tools via [docs/TELEMETRY_API.md](docs/TELEMETRY_API.md). |

---

## License

[MIT License](LICENSE) © 2026 AFangTeam.
