"""Bounded public telemetry projection for the 3D Orbital Visualizer."""

from __future__ import annotations

import datetime as dt
from typing import Any

from .config import ROLE_IDS
from .freshness import effective_quotas, parse_timestamp


def _is_fresh(stamp: str | None, now: dt.datetime, window_sec: int = 300) -> bool:
    ts = parse_timestamp(stamp)
    return ts is not None and 0 <= (now - ts).total_seconds() < window_sec


def project_orbit(snapshot: dict[str, Any], now: dt.datetime | None = None) -> dict[str, Any]:
    """Project cockpit state into 3D orbit nodes, session satellites, directed arcs, and logs."""
    is_demo = bool(snapshot.get("is_demo", False))
    if is_demo:
        now = parse_timestamp(snapshot.get("server_time")) or now
    now = now or dt.datetime.now(dt.timezone.utc)
    config = snapshot.get("config", {})
    roles_cfg = config.get("roles", {})
    quotas = effective_quotas(snapshot.get("quotas", {}), config, now)
    sessions = snapshot.get("sessions", [])
    tasks = snapshot.get("tasks", [])
    dispatches = snapshot.get("dispatches", [])

    nodes: list[dict[str, Any]] = []
    for role_id in ROLE_IDS:
        rc = roles_cfg.get(role_id, {})
        q = quotas[role_id]
        remaining = q["remaining_pct"]

        # Collect active satellites from observed running sessions + in-progress tasks
        sats: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for s in sessions:
            if s.get("role") == role_id and s.get("status") == "running":
                sid = str(s.get("session_id") or "")
                if sid and sid not in seen_ids:
                    seen_ids.add(sid)
                    sats.append({
                        "id": sid,
                        "label": str(s.get("label") or sid),
                        "task_id": s.get("task_id"),
                    })
        for t in tasks:
            if t.get("owner") == role_id and t.get("status") == "in_progress":
                tid = str(t.get("task_id") or "")
                if tid and not any(s.get("task_id") == tid for s in sats):
                    sats.append({
                        "id": tid,
                        "label": str(t.get("title") or tid),
                        "task_id": tid,
                    })

        if remaining is None:
            pressure = "unknown"
        elif remaining <= 15:
            pressure = "critical"
        elif remaining <= 30:
            pressure = "warning"
        else:
            pressure = "normal"

        nodes.append({
            "id": role_id,
            "name": rc.get("name", role_id.title()),
            "provider": rc.get("provider", ""),
            "role_en": rc.get("role_en", ""),
            "role_zh": rc.get("role_zh", ""),
            "color": rc.get("color", "#3B82F6"),
            "accent": rc.get("accent", "#7C3AED"),
            "radius": float(rc.get("radius", 0.35)),
            "remaining_pct": remaining,
            "burn_rate_pct_per_h": q.get("burn_rate_pct_per_h"),
            "eta_minutes": q.get("eta_minutes"),
            "resets_at": q.get("resets_at"),
            "window": q.get("window_label", "unknown"),
            "windows": q.get("windows", []),
            "source": q.get("source", "unconfigured"),
            "synced_at": q.get("synced_at"),
            "reliability": "demo" if is_demo else q["reliability"],
            "pressure": pressure,
            "concurrent": len(sats),
            "satellites": sats[:8],
            "active": len(sats) > 0,
        })

    links: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []
    for ev in dispatches[:12]:
        src = ev.get("source")
        tgt = ev.get("target")
        if src not in ROLE_IDS or tgt not in ROLE_IDS or src == tgt:
            continue
        is_active = ev.get("status") == "active" and (is_demo or _is_fresh(ev.get("at"), now, 900))
        events.append({
            "id": ev.get("event_id"),
            "source": src,
            "target": tgt,
            "kind": ev.get("kind", "dispatch"),
            "summary": ev.get("summary", ""),
            "status": ev.get("status", "logged"),
            "task_id": ev.get("task_id"),
            "receipt_hash": ev.get("receipt_hash"),
            "at": ev.get("at"),
            "active": is_active,
        })
        existing = next((l for l in links if l["source"] == src and l["target"] == tgt), None)
        if not existing:
            links.append({
                "source": src,
                "target": tgt,
                "kind": ev.get("kind", "dispatch"),
                "active": is_active,
            })
        elif is_active:
            existing["active"] = True

    return {
        "schema_version": 1,
        "is_demo": is_demo,
        "server_time": snapshot.get("server_time"),
        "routing": snapshot.get("routing", {}),
        "nodes": nodes,
        "links": links,
        "events": events,
    }
