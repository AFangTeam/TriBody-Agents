---
name: tribody-setup
description: Interview-first onboarding and three-body multi-agent orchestration skill for TriBody. Always interviews the user's real workflow before analyzing it against TriBody principles and generating tailored configuration.
---

# TriBody Setup & Orchestration Skill

Use this skill when a user wants to configure a multi-agent workflow with TriBody or connect their agents to the TriBody Cockpit and 3D Orbital Visualizer.

## Mandatory 3-Phase Protocol

### Phase 1: Workflow Discovery Interview (Before Any Config Edits)

Do NOT copy someone else's personal rules onto the user. Before generating `data/config.json` or any `AGENTS.md` snippet, ask the user the structured questions in `docs/WORKFLOW_INTERVIEW.md`:

1. **Available models & tools**: Which 2–3 models, CLIs, or IDEs do they actually subscribe to or pay for, and which one runs out of quota fastest?
2. **Primary workload**: What makes up 80% of their weekly tasks (coding, data/research, creative/writing, ops/automation, mixed)?
3. **Pain points**: Where do sessions usually go wrong (context bloat, rework loops, burning expensive tokens on routine edits, losing track of parallel tasks)?
4. **Human approval boundaries**: Which actions must NEVER run unattended in their environment (e.g., destructive deletes, deployments, external messages, billing)?
5. **Cockpit preference**: Do they want Demo Mode first to explore the 3D orbit, a secondary-monitor `/orbit` view, or live CLI/HTTP telemetry wired into their tools?

### Phase 2: Analyze Against the Five TriBody Principles

Map the user's answers onto the five principles from `docs/ARCHITECTURE.md`:

1. **Role Triangulation**: Assign their real tools to **Hub** (fast coordinator & verifier), **Executor** (heavy builder & tester), and **Advisor** (scarce, high-taste/high-reasoning gatekeeper). If they only have two tools, combine Hub + Advisor with stricter gate rules.
2. **Budget-Aware 3-Track Routing**: Define their concrete thresholds for Track 0 (direct small tasks), Track 1 (local zero-LLM compression), and Track 2 (heavy executor handoff), plus dynamic fallback when Hub or Executor quota drops.
3. **Scarce Advisor 3-Gate Protection**: Restrict the most expensive model to 3 high-leverage gates (`visual_or_tone`, `major_plan_fork`, `rework_arbitration`) with concise zero-tool briefs and a rolling 5-hour cap.
4. **Single-Axis Dispatch & Deterministic Verification**: One clear goal per handoff, explicit non-goals, machine-verifiable receipts (`python3 -m tribody verify`), and a hard rework circuit-breaker at attempt 3.
5. **Context Hygiene & Session Rotation**: Keep hub context lean, avoid dumping raw logs/images into the coordinator, and rotate sessions with a brief handoff summary before context degrades.

Present a concise analysis table (`Your Workflow -> TriBody Mapping -> Proposed Rules & Thresholds`) and wait for user confirmation.

### Phase 3: Apply Configuration, Launch & Verify

Only after confirmation:

1. Run `python3 -m tribody init` and write the tailored role names, providers, and thresholds to `data/config.json`.
2. Render a customized rule snippet from `templates/AGENTS_SNIPPET.template.md` for the user's workspace (without copying unrelated personal rules).
3. Start the Cockpit (`bash scripts/start.sh` or `bash scripts/start.sh --demo`) and run `python3 scripts/verify_setup.py`.
4. Report the verified URLs (`/`, `/orbit`, `/widget`), config path, and one concrete starter task to try.
