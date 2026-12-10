# Agent Onboarding Guide (`AGENT_START.md`)

This guide defines the executable setup flow when a user hands this repository to an AI coding agent.

## Non-Negotiable Sequence

**Never skip Phase 1.** Every user has different subscriptions, quota limits, operating systems, and daily tasks. Importing a rigid personal setup creates friction instead of leverage.

---

## Phase 1 — Interview the User's Workflow

Ask the 5 concise questions in [WORKFLOW_INTERVIEW.md](WORKFLOW_INTERVIEW.md). Keep it conversational and fast (one turn of questions is ideal).

Wait for the user's answers before modifying `data/config.json` or writing workflow rules.

---

## Phase 2 — Analyze With TriBody Principles

Using [ARCHITECTURE.md](ARCHITECTURE.md), reply with a short, concrete design proposal:

1. **Role Assignment**: Which of the user's models/tools plays **Hub**, **Executor**, and **Advisor** (or a 2-model adaptation).
2. **Track Boundaries**: What stays on Track 0 (direct), what gets compressed locally on Track 1, and what gets dispatched to Track 2.
3. **Quota & Gate Guardrails**: Custom percentages for thin-hub mode, executor recovery, advisor circuit-breaker, and rolling 5h gate cap.
4. **Approval Boundaries**: Actions that always pause for a human decision in the Cockpit.
5. **Telemetry Wiring**: Whether to start in `--demo` preview, update via CLI/API (`python3 -m tribody quota|task|dispatch|session`), or wire into session hooks (`python3 -m tribody status --hook`).

Ask the user to confirm or tweak the proposal.

---

## Phase 3 — Install, Configure, Launch, Verify

After confirmation, execute:

1. **Initialize clean workspace**:
   ```bash
   python3 -m tribody init
   ```
2. **Apply agreed role names, providers, and thresholds** to `data/config.json` (see `templates/config.example.json`), setting `workflow_profile.interview_completed` to `true`.
3. **Generate tailored agent rules** from `templates/AGENTS_SNIPPET.template.md` and show the user where to place them (do not overwrite existing global user rules without permission).
4. **Run end-to-end verification**:
   ```bash
   python3 scripts/verify_setup.py
   ```
5. **Launch the Cockpit**:
   - Instant visual preview: `bash scripts/start.sh --demo` (Windows: double-click `scripts\start-demo.cmd` or `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Demo -Open`)
   - Clean live workspace: `bash scripts/start.sh` (Windows: double-click `scripts\start.cmd` or `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1 -Open`)
6. **Report back clearly**:
   - Local workspace path (`data/config.json`)
   - Cockpit URL (`http://127.0.0.1:8765/`)
   - Fullscreen 3D Orbit URL (`http://127.0.0.1:8765/orbit`)
   - Floating Widget URL (`http://127.0.0.1:8765/widget`)
   - Verification pass/fail summary and one starter command to test a live dispatch arc.
