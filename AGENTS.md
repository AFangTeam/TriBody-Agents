# TriBody Agent Guide

TriBody is a three-body multi-agent orchestration cockpit and 3D orbital telemetry visualizer.

## Core Onboarding Rule: Interview First, Configure Second

When a user asks you to install or set up TriBody on their machine, **do not write their personal rules or overwrite their `data/config.json` immediately**.

Follow [docs/AGENT_START.md](docs/AGENT_START.md) and [docs/WORKFLOW_INTERVIEW.md](docs/WORKFLOW_INTERVIEW.md):

1. **Interview the user about their own workflow first** (their available models/subscriptions, daily task types, quota/context pain points, and approval boundaries).
2. **Analyze their workflow against the five TriBody principles** in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and present a clear, tailored recommendation (including a 2-role fallback if they only use two models).
3. **Configure and launch only after they confirm**: generate their local `data/config.json` and rule snippet, start the local Cockpit + 3D Orbit server, and run `python3 scripts/verify_setup.py`.

## Repository Boundaries

- Runtime state lives in `data/` (or `$TRIBODY_HOME`) and is gitignored. Never commit personal logs, credentials, or local workspace paths.
- Keep synthetic demo data (`--demo`) clearly separated from live telemetry. Never present demo numbers as live measurements.
- Use `python3 -m unittest discover -s tests` and `python3 scripts/privacy_audit.py` before pushing changes.
