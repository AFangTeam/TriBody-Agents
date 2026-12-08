# Tailored Three-Body Agent Rules (Template)

> Generate this snippet **only after** completing Phase 1 (Workflow Discovery Interview) and Phase 2 (TriBody Analysis) with the user. Replace all `{{PLACEHOLDERS}}` with the user's confirmed tools and thresholds.

## Role Mapping
- **Hub (`{{HUB_MODEL}}`)**: Coordinator, intent translator, receipt verifier, and user-facing communicator.
- **Executor (`{{EXECUTOR_MODEL}}`)**: Heavy lifting — multi-file code, write-run-fix loops, scripts, data, and automated verification.
- **Advisor (`{{ADVISOR_MODEL}}`)**: Scarce senior consultant reserved strictly for 3 gates (`visual_or_tone`, `major_plan_fork`, `rework_arbitration`).

## 3-Track Routing
- **Track 0 (Hub Direct)**: Pure Q&A, drafting, or tiny edits (<= 1 file, <= 30 lines, no debug loops).
- **Track 1 (Local Compression)**: Compress large files/logs with a local script into <= 2 KB before any LLM reads them.
- **Track 2 (Executor Handoff)**: Multi-file edits, debugging loops, >3 file reads, or heavy builds go to `{{EXECUTOR_MODEL}}` using the 4-part single-axis brief.

## Dynamic Quota Guardrails
- Check `python3 -m tribody status` before major dispatches.
- Hub < `{{HUB_THIN_PCT}}%`: switch Hub to thin coordinator mode (intent, dispatch, receipt only).
- Executor < `{{EXECUTOR_RECOVERY_PCT}}%`: pause heavy dispatches and handle small work directly on Hub.
- Advisor < `{{ADVISOR_BREAKER_PCT}}%`: trip Advisor circuit breaker (0 automatic gate calls).

## Verification & Rework Limits
- Never treat "command exited" as verified; generate and check receipts via `python3 -m tribody verify`.
- Stop after **3 rework rounds** on the same task to run a root-cause check with the user.

## Human Approval Boundaries
Always pause and ask the user before:
{{USER_APPROVAL_BOUNDARIES}}
