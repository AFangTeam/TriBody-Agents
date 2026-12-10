<p align="center">
  <img src="assets/tribody-icon.png" alt="TriBody Agents icon" width="112" height="112">
</p>

<h1 align="center">TriBody Agents</h1>

<p align="center">
  <a href="README.md">简体中文</a> · English
</p>

<p align="center">
  <strong>A zero-permission three-body multi-agent orchestration Web App (PWA) and 3D orbital visualizer.</strong><br>
  Watch your agents orbit, pulse, pass tasks along light streams, spin up session satellites, and burn quota—on your main screen, in a menu-bar-style dropdown, or on an iPad over LAN.
</p>

> **Language note:** This repository defaults to Simplified Chinese (`README.md` and the initial Web App view). Click **EN** in the top bar (or open `/?lang=en`) to switch the entire Cockpit and 3D Orbit to English at any time.

---

## Watch TriBody Agents in Action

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

## Live Preview

### Full-Page Three-Body Cockpit (SVG Quota Rings + 3D Orbit + Active Tasks)
![TriBody Agents full-page dark view showing three SVG circular quota rings and the interactive 3D collaboration orbit](assets/screenshots/cockpit-dark.png)

### Zero-Permission Web-App Menu-Bar Dropdown (`M`)
No macOS Accessibility permissions, no Screen Recording prompts, and no native installer required. Click the compact 3-ring status pill in the top bar (or press `M`) to drop down a menu-bar-style HUD—or pop it out at `/widget`.

![TriBody Web-App Menu-Bar Dropdown Popover showing three mini quota rings, pending decision choices, and running task charge bars](assets/screenshots/menubar-dropdown.png)

### Fullscreen 3D Orbital HUD for Secondary Monitors & iPad (`/orbit`)
![TriBody Fullscreen 3D Orbital HUD with live side quota rings](assets/screenshots/orbit-fullscreen.png)

---

## Why TriBody Agents?

Running multiple AI models side by side usually creates two headaches: burning scarce top-tier model quota on routine chores, and losing track of which agent is actually working on what.

**TriBody Agents** organizes your AI stack into three clear roles—**Hub**, **Executor**, and **Advisor**—inside one lightweight, zero-dependency **Web App (PWA)**:

- **Full-Page Three-Body Cockpit (`/`)**: SVG circular quota rings with live burn rate, ETA & reset countdown, dynamic 3-track routing banner, pending human decisions, active task charge bars with timeline drawer, dispatch & receipt feed, scarce-advisor 5h gate ledger, token usage charts, and `⌘K` command palette.
- **Interactive 3D Orbital Visualizer (`/orbit`)**: three optical-volume planets orbiting smoothly, pulsing activity rings, luminous Bezier light-stream handoffs (`Dispatch` / `Receipt` / `Consult`), and **3D orbiting Session Satellites** around each planet.
- **Zero-Permission Menu-Bar Dropdown (`M`) & Pop-Out Widget (`/widget`)**: get the exact compact menu-bar overview inside your browser or installed Web App without granting any macOS or Windows system permissions.
- **Supervision-First iPad / LAN Mode (`--lan --read-only-lan`)**: open the Cockpit or `/orbit` on an iPad on the same Wi-Fi to supervise progress—deliberately **without** per-agent direct-chat steering clutter.
- **Installable PWA**: use macOS Safari *Add to Dock*, Chrome/Edge *Install App*, or iPad Safari *Add to Home Screen* to run TriBody in its own standalone window.
- **Configurable Real Executor Runner (`dispatch --exec`)**: Ships a configurable command template (default `codex exec`; dry-run by default, add `--run --wait --verify-cmd` to execute without `shell=True` or credential forwarding), driving `queued → running → done_unverified → verified`, automatic SHA-256 verification, and live orbit handoff arcs.
- **Opt-In Metadata-Only Session Collector (`collect --once / --watch`)**: Off by default; when explicitly enabled, reads only file counts and `mtime` from `~/.codex/sessions` (**never reads transcripts, never exposes local paths, never fabricates quotas**) so live planets naturally orbit real active satellites.
- **Critical-Project Advisor Override**: For high-stakes projects you care deeply about, use `--priority critical`, `routing.must_consult_projects`, and `gate --override` so budget-saving rules never over-optimize away Advisor review (logged transparently with `override=true`).

---

## Get Started With Your Agent (Interview-First)

TriBody removes all author-specific personal rules and private paths. **Before your Agent configures anything**, it interviews you about *your own* workflow, analyzes it against the five universal TriBody principles, and tailors the setup to the tools you actually use.

Give this repository URL and prompt to your coding agent (Antigravity, Claude Code, Codex, Cursor, or any agent with terminal access):

> Install https://github.com/AFangTeam/TriBody-Agents on this machine. Read README.en.md, docs/AGENT_START.md, and docs/WORKFLOW_INTERVIEW.md first.
>
> IMPORTANT: Do NOT write my configuration or agent rules yet. Start with Phase 1 (Workflow Discovery Interview): ask me about the AI models/tools I actually use, my daily work types, my quota or context pain points, and what actions require my approval. Then analyze my answers using the five TriBody orchestration principles, propose a tailored setup, and only after I confirm, generate my local config, launch the Cockpit + 3D Orbit Web App, and run scripts/verify_setup.py.

Included onboarding guides:
- [Agent onboarding protocol](docs/AGENT_START.md)
- [Workflow discovery interview & mapping rubric](docs/WORKFLOW_INTERVIEW.md)
- [Five universal TriBody principles](docs/ARCHITECTURE.md)
- [Reusable Agent skill](.agents/skills/tribody-setup/SKILL.md)

---

## Manual Quickstart (Zero External Dependencies)

Requires **Python 3.10+** only (pure Python standard library + zero-build browser Canvas/SVG). Works on macOS, Linux, Windows, and iPad browsers.

### macOS / Linux

```bash
git clone https://github.com/AFangTeam/TriBody-Agents.git
cd TriBody-Agents
bash scripts/setup.sh

# Preview immediately with live-animated 3D Demo telemetry
bash scripts/start.sh --demo

# Start live workspace with read-only iPad / LAN supervision
bash scripts/start.sh --lan --read-only-lan
```

### Windows (One-Click `.cmd` or PowerShell)

After cloning or extracting the ZIP, you can **double-click** `scripts\setup.cmd` to initialize and `scripts\start-demo.cmd` to launch Demo Mode in your browser (`scripts\start.cmd` starts Live Mode and auto-opens the browser), or run from PowerShell:

```powershell
git clone https://github.com/AFangTeam/TriBody-Agents.git
cd TriBody-Agents
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Demo -Open

# Read-only LAN / iPad supervision (allow Python on Private networks only in Windows Defender Firewall)
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Lan -ReadOnlyLan -Open
```

> **Windows Notes**: `setup.ps1` and `start.ps1` automatically skip Microsoft Store `WindowsApps` stub shims. In **Edge / Chrome**, click **Install App** in the address bar for a standalone window (non-Apple platforms automatically show `Ctrl+K` for the command palette).

### Or Download the Latest Release ZIP

You can also grab `TriBody-Agents.zip` directly from [Latest Release](https://github.com/AFangTeam/TriBody-Agents/releases/latest) without git (on Windows, extract and double-click `scripts\setup.cmd` then `scripts\start-demo.cmd`):

```bash
curl -fL -o TriBody-Agents.zip https://github.com/AFangTeam/TriBody-Agents/releases/latest/download/TriBody-Agents.zip
unzip TriBody-Agents.zip
cd TriBody-Agents
bash scripts/setup.sh
bash scripts/start.sh --demo
```

Open in your browser (append `?lang=en` for English immediately):
- **Full AI Cockpit Web App:** <http://127.0.0.1:8765/?lang=en>
- **Fullscreen 3D Orbit HUD (secondary monitor / iPad):** <http://127.0.0.1:8765/orbit?lang=en>
- **Pop-Out Mini HUD:** <http://127.0.0.1:8765/widget?lang=en>

---

## First Verifiable Starter Task

With the server running in Live Mode (`bash scripts/start.sh`), run these four commands from another terminal (or drop a `.json` event file into `data/inbox/`):

```bash
# 1. Push sample quota telemetry
python3 -m tribody quota hub --remaining 82 --burn 4.5 --window "7d window"
python3 -m tribody quota executor --remaining 66 --burn 8.0 --window "5h window"
python3 -m tribody quota advisor --remaining 58 --burn 1.5 --window "5h window"

# 2. Check dynamic routing recommendation
python3 -m tribody status --lang en

# 3. Spin up a 3D Session Satellite around Executor
python3 -m tribody session S-01 --role executor --label "Run test suite" --status running

# 4. Light up a live Dispatch light stream (or add --exec codex --run --wait --verify-cmd to run a real Executor + SHA-256 verification)
python3 -m tribody dispatch --from hub --to executor --kind dispatch "Implement CSV export + tests"

# 5. (Optional) Explicitly run the opt-in metadata-only local session collector
python3 -m tribody collect --once --enable

# 6. (Optional) Force Advisor consultation on a critical project (don't over-save!)
python3 -m tribody status --priority critical --lang en --json
```

See [docs/TELEMETRY_API.md](docs/TELEMETRY_API.md) for the complete REST API, zero-permission `data/inbox/` drop-in collector, SessionStart hook integration (`--hook`), and deterministic SHA-256 verification CLI.

---

## Capability & Verification Boundary

| Area | Status | Notes |
|---|---|---|
| Local Python 3.10+ server, CLI, routing, gate ledger & inbox collector | Built & tested | Verified via `unittest`, `scripts/verify_setup.py`, and `scripts/verify_release_install.py` (Desktop VM workflow template in [docs/desktop-vm.yml](docs/desktop-vm.yml)). |
| Full-page Cockpit, 3D Orbit + Session Satellites, Menu-Bar Dropdown & PWA | Built & browser-verified | Verified in headless Chrome (desktop + narrow viewport, 8 checks, zero console/page errors). |
| iPad / LAN read-only supervision (`--lan --read-only-lan`) | Built & tested | Localhost writes allowed, non-loopback writes blocked (`HTTP 403`) when `--read-only-lan` is enabled. |
| Privacy & personal-rule isolation | Audited | Automated check via `scripts/privacy_audit.py`; runtime `data/` is gitignored. |
| Windows Cloud VM execution (Server 2022 / 2025) | Verified on 4-OS CI | [.github/workflows/desktop.yml](.github/workflows/desktop.yml) passes on `windows-2022` (Python 3.11) and `windows-2025` (Python 3.13), exercising `setup.ps1`/`setup.cmd`, 28 unit tests (including mock `codex.cmd` executor & SHA-256 verification), Chinese CLI without `PYTHONUTF8`, clean ZIP install, and Playwright Chromium rendering (alongside `macos-latest` and `ubuntu-latest`). |
| Physical Windows 10/11 & live `codex` CLI integration | Pending physical device verification | All automated flows are verified on Windows Server VMs; real-world `codex` CLI execution, Windows Defender LAN prompts, and Edge PWA installation remain to be confirmed on a physical Windows PC. |
| Per-agent direct-chat steering & native OS menu-bar binaries | Intentionally excluded | Kept strictly supervision-first and zero-permission across macOS, Windows, Linux, and iPadOS. |

---

## Contributing & License

Contributions are welcome—see [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

[MIT License](LICENSE) © 2026 AFangTeam.
