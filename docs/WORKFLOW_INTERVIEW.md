# Workflow Discovery Interview (`WORKFLOW_INTERVIEW.md`)

Use these five questions **before** configuring TriBody for a new user. The goal is to adapt the Three-Body principles to the user's real stack rather than forcing someone else's habits onto them.

## The 6 Interview Questions

1. **Your AI Stack & Quotas**
   - Which AI models, coding CLIs, or IDEs do you currently use (e.g., Gemini, Codex, Claude Code, Cursor, local models, API keys)?
   - Which one has the tightest rate limit or highest cost per session?

2. **Your Daily Workload**
   - What tasks take most of your time? (e.g., multi-file coding & debugging, data analysis/scripts, writing/content, UI/visual design, DevOps, mixed)

3. **Your Biggest Friction Today**
   - What annoys you most in your current workflow? (e.g., burning top-tier model quota on trivial tasks, long sessions getting dumb from context bloat, rework loops, or losing track of parallel agent sessions)

4. **Your Hard Approval Boundaries**
   - Which actions in your work must *always* stop and ask you before executing? (e.g., `git push`, production deploy, file deletion, publishing posts, spending money, sending messages)

5. **How You Want to Use the Cockpit & 3D Orbit**
   - Do you want to explore with **Demo Mode** first, hang the **3D Orbital HUD** (`/orbit`) on a secondary screen, or enable the opt-in metadata-only local session collector?
   - Which UI language do you prefer by default (`zh` or `en`)?

6. **Critical Projects Where You Must Consult Your Advisor (Don't Over-Save!)**
   - Which high-stakes projects or topics should **always** consult your flagship Advisor model (`routing.must_consult_projects` or `--priority critical`) before building—so the budget-saving rules never over-optimize away quality on work you care deeply about?

---

## Mapping Rubric (For the Agent's Analysis)

| User Situation | Recommended TriBody Adaptation |
|---|---|
| Has 3 tiers (fast/abundant + strong coding CLI + scarce top reasoning/taste model) | Classic Three-Body: **Hub** (coordinate & verify) + **Executor** (heavy build/test) + **Advisor** (3-gate consult only). |
| Has only 2 models (e.g., fast model + strong coding model) | Assign fast model as **Hub**, strong model as **Executor**, and use **Advisor** slot for explicit plan/review checkpoints on the stronger model with strict brief compression. |
| Uses 1 platform with multiple model tiers (e.g., Flash / Sonnet / Opus) | Map lightweight tier to **Hub**, workhorse coding tier to **Executor**, and flagship tier to **Advisor**. |
| Mostly writing/research rather than multi-file code | Keep Track 0 wider for drafting; route web/log summarization to Track 1 scripts; reserve Advisor for structural/tone gates. |
| Tight weekly quota on Executor | Lower `executor_recovery_threshold_pct` awareness and widen Track 0 when Executor drops below 20%. |
| Tight 5h quota on Advisor | Keep `advisor_gates.normal_limit` at 2–3, enforce concise zero-tool briefs, and enable `advisor_breaker_threshold_pct` at 30%. |
