"""Opt-in local quota polling. Keep provider snapshots separate from manual telemetry."""

from __future__ import annotations

import datetime as dt
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import ROLE_IDS, _atomic_write_json, load_config
from .freshness import OFFICIAL_SOURCES, effective_quotas, parse_timestamp
from .official_quota import QuotaError, fetch_agy, fetch_codex, parse_claude_statusline
from .store import _read_json

POLL_SECONDS = 60
PROVIDERS = {
    "gemini": "agy_gemini", "antigravity": "agy_gemini", "antigravity gemini": "agy_gemini",
    "claude": "agy_shared", "antigravity claude": "agy_shared", "claude/gpt": "agy_shared",
    "codex": "codex", "openai codex": "codex", "claude code": "claude_code",
}


def sources(config: dict) -> dict[str, str]:
    selected = {}
    for role in ROLE_IDS:
        entry = config["roles"][role]
        source = entry.get("quota_source", "auto")
        if source == "auto":
            source = PROVIDERS.get(str(entry.get("provider", "")).strip().lower(), "manual")
        selected[role] = source if source in OFFICIAL_SOURCES else "manual"
    return selected


def _timestamp() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def _read_cache(data_dir: Path) -> dict:
    cache = _read_json(data_dir / "quota-sync.json", {})
    return cache if isinstance(cache, dict) else {}


def merge_quotas(data_dir: Path, manual: dict, config: dict, now=None) -> dict:
    """Match by provider, never by role index. A newer calibration wins until the next sample."""
    cache = _read_cache(data_dir)
    merged = dict(manual)
    for role, source in sources(config).items():
        if source == "manual":
            continue
        row = (_read_json(data_dir / "claude-quota.json", {}) if source == "claude_code"
               else cache.get("records", {}).get(source))
        if not isinstance(row, dict) or row.get("source") != source:
            continue
        saved = parse_timestamp(manual[role].get("synced_at"))
        sampled = parse_timestamp(row.get("synced_at"))
        if sampled and (not saved or saved <= sampled):
            merged[role] = row
    return effective_quotas(merged, config, now)


def save_claude_statusline(data_dir: Path, payload: dict) -> dict:
    """Keep only the rate-limit fields, never the raw status line."""
    path = data_dir / "claude-quota.json"
    try:
        record = dict(parse_claude_statusline(payload), source="claude_code", synced_at=_timestamp())
    except QuotaError:
        previous = _read_json(path, {})
        if previous.get("remaining_pct") is not None:
            _atomic_write_json(path, {"source": "claude_code", "synced_at": previous["synced_at"],
                                      "remaining_pct": None, "reliability": "stale"})
        raise
    _atomic_write_json(path, record)
    return record


def sample(config: dict) -> dict:
    """Query each selected CLI once. A failure on one CLI cannot hide another's result."""
    started = _timestamp()
    wanted = set(sources(config).values())
    records, errors = {}, {}
    with ThreadPoolExecutor(max_workers=2) as executor:
        jobs = {}
        agy = wanted & {"agy_gemini", "agy_shared"}
        if agy:
            jobs[executor.submit(fetch_agy)] = agy
        if "codex" in wanted:
            jobs[executor.submit(fetch_codex)] = {"codex"}
        for future, keys in jobs.items():
            try:
                result = future.result()
                if "codex" in keys:
                    result = {"codex": result}
                for key in keys:
                    if key in result:
                        records[key] = dict(result[key], source=key, synced_at=started)
                    else:
                        errors[key] = "unavailable"
            except QuotaError as exc:
                errors.update(dict.fromkeys(keys, str(exc)))
    return {"records": records, "errors": errors, "started_at": started, "checked_at": _timestamp()}


def publish_sample(data_dir: Path, result: dict) -> None:
    # Preserve last success time for diagnostics. A failed refresh must not advertise
    # an old balance as current, nor silently restore a superseded manual value.
    cache = _read_cache(data_dir)
    if cache.get("started_at", "") > result["started_at"]:
        return  # A newer CLI or background refresh already completed.
    previous = cache.get("records", {})
    for key in result["errors"]:
        if key in previous:
            result["records"][key] = {
                "source": key, "synced_at": previous[key]["synced_at"],
                "remaining_pct": None, "reliability": "stale",
            }
    _atomic_write_json(data_dir / "quota-sync.json", result)


class QuotaSync:
    """One worker per server. Neither HTTP reads nor dashboard tabs spawn CLIs."""

    def __init__(self, data_dir: Path, demo: bool = False):
        self.data_dir = data_dir
        self.settings = data_dir / "quota-auto.json"
        self.enabled = _read_json(self.settings, {}).get("enabled") is True
        self.demo = demo
        self.running = False
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._generation = 0

    def status(self, config: dict) -> dict[str, Any]:
        cache = _read_cache(self.data_dir)
        return {"enabled": self.enabled, "running": self.running,
                "checked_at": cache.get("checked_at"), "errors": cache.get("errors", {}),
                "sources": sources(config), "interval_seconds": POLL_SECONDS}

    def _schedule(self, delay: int = 0) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
        if self.enabled and not self.demo and not self.running:
            self._timer = threading.Timer(delay, self._run, args=(self._generation,))
            self._timer.daemon = True
            self._timer.start()

    def set_demo(self, demo: bool) -> None:
        with self._lock:
            self.demo = demo
            self._generation += 1
            self._schedule()

    def configure(self, enabled: bool) -> None:
        with self._lock:
            if self.demo:
                raise ValueError("demo_read_only")
            if self.enabled != enabled:
                _atomic_write_json(self.settings, {"enabled": enabled})
                self.enabled = enabled
                self._generation += 1
            if not enabled:
                _atomic_write_json(self.data_dir / "quota-sync.json", {})
            self._schedule()

    def _run(self, generation: int) -> None:
        with self._lock:
            if generation != self._generation or self.running or not self.enabled or self.demo:
                return
            self.running = True
        try:
            result = sample(load_config(self.data_dir))
            with self._lock:
                if generation == self._generation:
                    publish_sample(self.data_dir, result)
        finally:
            with self._lock:
                self.running = False
                self._schedule(POLL_SECONDS if generation == self._generation else 0)
