# Single-Axis Task Brief

## 1. Request and scope
Quote the request, name one goal and list exclusions. Keep the brief under 2 KB.

## 2. Protected Invariants and Counterexample
List thresholds, required fields and gates. Give one regression case.
If a change would omit a required field, stop and report the conflict.

## 3. Execution and checks
Specify the profile, commands, expected outputs and any human checks.
For persistent visual work, set a timeout and log inspections and fixes.

## 4. Evidence and review
Report observed results and unresolved decisions. Mark high-risk or release
work with `--high-risk` or `--release`. After machine checks, an independent
read-only reviewer supplies `--review` JSON with `verdict` set to `PASS`
and the exact receipt `task_id` and current `snapshot_hash`.
