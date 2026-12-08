"""Zero-permission optional telemetry collectors (JSON drop-in inbox + generic file watcher)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .store import TriBodyStore


class InboxCollector:
    """Ingests structured JSON event files dropped into `<data_dir>/inbox/`.

    Requires zero OS permissions: any local script, cron job, or agent hook can write
    a `.json` file into `data/inbox/` and TriBody applies it atomically on poll.

    Supported payloads (single object or list of objects):
      {"type": "quota", "role": "executor", "remaining_pct": 68.0, "burn_rate_pct_per_h": 6.2, "resets_at": "..."}
      {"type": "session", "session_id": "S-1", "role": "executor", "label": "Run tests", "status": "running"}
      {"type": "dispatch", "source": "hub", "target": "executor", "kind": "dispatch", "summary": "...", "status": "active"}
      {"type": "task", "title": "...", "owner": "executor", "stage": "execute", "progress": 60}
      {"type": "decision", "question": "...", "options": ["A", "B"], "recommended": "A"}
      {"type": "tokens", "date": "2026-12-09", "hub": 120000, "executor": 480000, "advisor": 24000}
    """

    def __init__(self, store: TriBodyStore) -> None:
        self.store = store
        self.inbox_dir = store.data_dir / "inbox"
        self.processed_dir = self.inbox_dir / "processed"
        self.inbox_dir.mkdir(parents=True, exist_ok=True)
        self._last_mtime_ns = -1

    def poll(self, min_interval_sec: float = 0.0) -> int:
        try:
            mtime_ns = self.inbox_dir.stat().st_mtime_ns
        except OSError:
            return 0
        if min_interval_sec > 0 and mtime_ns == self._last_mtime_ns:
            return 0
        self._last_mtime_ns = mtime_ns
        applied = 0
        for path in sorted(self.inbox_dir.glob("*.json")):
            if not path.is_file():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                items = payload if isinstance(payload, list) else [payload]
                for item in items:
                    if isinstance(item, dict) and self._apply_event(item):
                        applied += 1
                self.processed_dir.mkdir(parents=True, exist_ok=True)
                dest = self.processed_dir / f"{int(time.time())}-{path.name}"
                path.replace(dest)
                # Keep processed history bounded
                old = sorted(self.processed_dir.glob("*.json"))
                for stale in old[:-100]:
                    stale.unlink(missing_ok=True)
            except (OSError, ValueError, KeyError):
                continue
        return applied

    def _apply_event(self, ev: dict[str, Any]) -> bool:
        kind = str(ev.get("type", "")).lower().strip()
        if kind == "quota":
            self.store.set_quota(
                role=str(ev.get("role", "")),
                remaining_pct=ev.get("remaining_pct"),
                burn_rate_pct_per_h=ev.get("burn_rate_pct_per_h"),
                window_label=str(ev.get("window_label", "5h window")),
                source=str(ev.get("source", "inbox")),
                eta_minutes=ev.get("eta_minutes"),
                resets_at=ev.get("resets_at"),
            )
            return True
        if kind == "session":
            self.store.upsert_session(
                session_id=str(ev.get("session_id", "")),
                role=str(ev.get("role", "executor")),
                label=str(ev.get("label", "")),
                status=str(ev.get("status", "running")),
                task_id=ev.get("task_id"),
            )
            return True
        if kind == "dispatch":
            self.store.record_dispatch(
                source=str(ev.get("source", "hub")),
                target=str(ev.get("target", "executor")),
                summary=str(ev.get("summary", "")),
                kind=str(ev.get("kind", "dispatch")),
                status=str(ev.get("status", "active")),
                task_id=ev.get("task_id"),
                receipt_hash=ev.get("receipt_hash"),
            )
            return True
        if kind == "task":
            task_id = ev.get("task_id")
            if task_id:
                try:
                    self.store.update_task(
                        str(task_id),
                        status=ev.get("status"),
                        owner=ev.get("owner"),
                        stage=ev.get("stage"),
                        progress=ev.get("progress"),
                        notes=ev.get("notes"),
                        rework_count=ev.get("rework_count"),
                        receipt_verified=ev.get("receipt_verified"),
                    )
                    return True
                except KeyError:
                    pass
            self.store.create_task(
                title=str(ev.get("title", "")),
                owner=str(ev.get("owner", "executor")),
                project=str(ev.get("project", "default")),
                notes=str(ev.get("notes", "")),
                track=str(ev.get("track", "track2")),
                status=str(ev.get("status", "in_progress")),
                stage=str(ev.get("stage", "execute")),
                progress=int(ev.get("progress", 25)),
            )
            return True
        if kind == "decision":
            self.store.create_decision(
                question=str(ev.get("question", "")),
                options=list(ev.get("options", [])),
                task_id=ev.get("task_id"),
                recommended=ev.get("recommended"),
            )
            return True
        if kind == "tokens":
            self.store.record_token_day(
                date_str=str(ev.get("date", "")),
                hub=int(ev.get("hub", 0)),
                executor=int(ev.get("executor", 0)),
                advisor=int(ev.get("advisor", 0)),
            )
            return True
        return False
