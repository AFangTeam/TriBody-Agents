"""Clearly-labeled synthetic telemetry for instant Demo mode without touching live data."""

from __future__ import annotations

import datetime as dt
import math
import time
from typing import Any

from .routing import evaluate_routing


def build_demo_snapshot(config: dict[str, Any], now_ts: float | None = None) -> dict[str, Any]:
    """Return a deterministic, gently evolving synthetic three-body telemetry snapshot."""
    ts = time.time() if now_ts is None else now_ts
    now_dt = dt.datetime.fromtimestamp(ts, tz=dt.timezone.utc)
    iso_now = now_dt.isoformat(timespec="seconds").replace("+00:00", "Z")

    wave = math.sin(ts / 18.0)
    drift = (ts % 3600) / 3600.0
    reset_7d = (now_dt + dt.timedelta(days=4, hours=11)).isoformat(timespec="seconds").replace("+00:00", "Z")
    reset_5h = (now_dt + dt.timedelta(hours=3, minutes=24)).isoformat(timespec="seconds").replace("+00:00", "Z")
    reset_adv = (now_dt + dt.timedelta(hours=4, minutes=12)).isoformat(timespec="seconds").replace("+00:00", "Z")

    quotas = {
        "hub": {
            "remaining_pct": round(max(12.0, 78.4 - drift * 4.2), 1),
            "burn_rate_pct_per_h": round(4.6 + 0.5 * wave, 1),
            "eta_minutes": 1020,
            "resets_at": reset_7d,
            "window_label": "7d window",
            "source": "demo",
            "synced_at": iso_now,
        },
        "executor": {
            "remaining_pct": round(max(15.0, 64.2 - drift * 7.8), 1),
            "burn_rate_pct_per_h": round(8.4 + 0.9 * math.cos(ts / 14.0), 1),
            "eta_minutes": 458,
            "resets_at": reset_5h,
            "window_label": "5h window",
            "source": "demo",
            "synced_at": iso_now,
        },
        "advisor": {
            "remaining_pct": round(max(20.0, 56.5 - drift * 1.4), 1),
            "burn_rate_pct_per_h": round(1.8 + 0.2 * math.sin(ts / 24.0), 1),
            "eta_minutes": 1880,
            "resets_at": reset_adv,
            "window_label": "5h window",
            "source": "demo",
            "synced_at": iso_now,
        },
    }

    sessions = [
        {"session_id": "S-HUB-01", "role": "hub", "label": "Route & review incoming brief", "status": "running", "task_id": "DEMO-01", "updated_at": iso_now},
        {"session_id": "S-HUB-02", "role": "hub", "label": "Verify SHA-256 test receipt", "status": "running", "task_id": "DEMO-02", "updated_at": iso_now},
        {"session_id": "S-EXE-01", "role": "executor", "label": "Implement 3D orbit satellites", "status": "running", "task_id": "DEMO-01", "updated_at": iso_now},
        {"session_id": "S-EXE-02", "role": "executor", "label": "Run unit test matrix & lint", "status": "running", "task_id": "DEMO-02", "updated_at": iso_now},
        {"session_id": "S-EXE-03", "role": "executor", "label": "Compress telemetry benchmark logs", "status": "running", "task_id": "DEMO-03", "updated_at": iso_now},
        {"session_id": "S-ADV-01", "role": "advisor", "label": "Gate #1: Review dark HUD contrast", "status": "running", "task_id": "DEMO-01", "updated_at": iso_now},
    ]

    t_start = (now_dt - dt.timedelta(minutes=14)).isoformat(timespec="seconds").replace("+00:00", "Z")
    tasks = [
        {
            "task_id": "DEMO-01",
            "title": "Build interactive 3D session satellites for orbital stage",
            "project": "TriBody UI",
            "owner": "executor",
            "track": "track2",
            "status": "in_progress",
            "stage": "execute",
            "progress": 68,
            "notes": "Single-axis brief dispatched by Hub; Advisor approved visual contrast gate.",
            "rework_count": 0,
            "receipt_verified": None,
            "events": [
                {"at": t_start, "detail": "Hub dispatched single-axis brief to Executor"},
                {"at": iso_now, "detail": "3D satellite depth clipping running — 28 tests pending"},
            ],
            "created_at": t_start,
            "updated_at": iso_now,
        },
        {
            "task_id": "DEMO-02",
            "title": "Verify deterministic snapshot receipt on clean worktree",
            "project": "Core Runtime",
            "owner": "hub",
            "track": "track1",
            "status": "review",
            "stage": "review",
            "progress": 90,
            "notes": "Unit tests green; awaiting final hash confirmation.",
            "rework_count": 0,
            "receipt_verified": True,
            "events": [
                {"at": t_start, "detail": "Executor returned SHA-256 receipt"},
                {"at": iso_now, "detail": "Hub verified clean worktree (PASS)"},
            ],
            "created_at": t_start,
            "updated_at": iso_now,
        },
        {
            "task_id": "DEMO-03",
            "title": "Arbitrate routing threshold when Executor drops under 20%",
            "project": "Orchestration",
            "owner": "advisor",
            "track": "gate",
            "status": "done",
            "stage": "done",
            "progress": 100,
            "notes": "Zero-tool concise brief resolved in 1 turn; saved to config.",
            "rework_count": 0,
            "receipt_verified": True,
            "events": [
                {"at": t_start, "detail": "Reserved Advisor gate (major_plan_fork)"},
                {"at": iso_now, "detail": "Policy approved and verified"},
            ],
            "created_at": t_start,
            "updated_at": iso_now,
        },
    ]

    decisions = [
        {
            "decision_id": "DEMO-D1",
            "task_id": "DEMO-01",
            "question": "Which view should open by default when monitoring from an iPad on LAN?",
            "options": [
                "Fullscreen 3D Orbit + live quota HUD (/orbit)",
                "Full Cockpit dashboard with live task queue (/)",
                "Compact floating HUD widget (/widget)",
            ],
            "recommended": "Fullscreen 3D Orbit + live quota HUD (/orbit)",
            "chosen": None,
            "status": "pending",
            "created_at": iso_now,
            "resolved_at": None,
        }
    ]

    dispatches = [
        {
            "event_id": "EV-DEMO-1",
            "source": "hub",
            "target": "executor",
            "kind": "dispatch",
            "summary": "Dispatched single-axis brief: 3D session satellites + unit tests",
            "status": "active",
            "task_id": "DEMO-01",
            "receipt_hash": None,
            "at": iso_now,
        },
        {
            "event_id": "EV-DEMO-2",
            "source": "hub",
            "target": "advisor",
            "kind": "consult",
            "summary": "Gate consultation (visual_or_tone): confirm sphere halo contrast",
            "status": "active",
            "task_id": "DEMO-01",
            "receipt_hash": None,
            "at": iso_now,
        },
        {
            "event_id": "EV-DEMO-3",
            "source": "executor",
            "target": "hub",
            "kind": "receipt",
            "summary": "Delivered verified receipt (28/28 tests passed)",
            "status": "verified",
            "task_id": "DEMO-02",
            "receipt_hash": "sha256:demo9f4c2b81",
            "at": iso_now,
        },
    ]

    gates = [
        {
            "event_id": "GATE-DEMO-1",
            "gate": "visual_or_tone",
            "reason": "Confirm 3D cockpit palette & satellite orbit legibility",
            "at": iso_now,
        }
    ]

    routing = evaluate_routing(quotas, gates, config, now=now_dt)

    return {
        "is_demo": True,
        "server_time": iso_now,
        "config": config,
        "quotas": quotas,
        "routing": routing,
        "tasks": tasks,
        "decisions": decisions,
        "sessions": sessions,
        "dispatches": dispatches,
        "gates": gates,
    }


def build_demo_tokens(days: int = 7) -> dict[str, Any]:
    today = dt.date.today()
    series: list[dict[str, Any]] = []
    for offset in range(days - 1, -1, -1):
        d = today - dt.timedelta(days=offset)
        idx = days - offset
        hub = 180_000 + (idx * 37_000) % 140_000
        executor = 640_000 + (idx * 91_000) % 380_000
        advisor = 42_000 + (idx * 19_000) % 55_000
        series.append({
            "date": d.isoformat(),
            "label": d.strftime("%m-%d"),
            "hub": hub,
            "executor": executor,
            "advisor": advisor,
            "total": hub + executor + advisor,
        })
    totals = {
        "hub": sum(r["hub"] for r in series),
        "executor": sum(r["executor"] for r in series),
        "advisor": sum(r["advisor"] for r in series),
    }
    grand = sum(totals.values())
    totals["total"] = grand
    shares = {k: (totals[k] / grand if grand else 0.0) for k in ("hub", "executor", "advisor")}
    return {
        "days": days,
        "totals": totals,
        "shares": shares,
        "series": series,
        "is_demo": True,
    }
