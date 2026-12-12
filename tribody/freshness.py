"""Use the same quota validity rules for displays, routing and advisor gates."""

from __future__ import annotations

import copy
import datetime as dt
from typing import Any

from .config import ROLE_IDS

OFFICIAL_SOURCES = ("agy_gemini", "agy_shared", "codex", "claude_code")
OFFICIAL_MAX_AGE_SECONDS = 300


def parse_timestamp(value: Any) -> dt.datetime | None:
    """Accept only unambiguous ISO timestamps with a UTC offset."""
    if not isinstance(value, str):
        return None
    try:
        stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return stamp if stamp.tzinfo is not None else None


def _before_reset(record: dict[str, Any], now: dt.datetime) -> bool:
    # Some providers omit the reset. The age limit still applies in that case.
    reset = record.get("resets_at")
    if reset is None:
        return True
    stamp = parse_timestamp(reset)
    return stamp is not None and now < stamp


def _reliability(q: dict[str, Any], now: dt.datetime, max_age: int) -> str:
    pct = q.get("remaining_pct")
    if pct is None:
        # A public projection may already have removed an expired percentage.
        return "stale" if q.get("reliability") == "stale" else "unconfigured"
    if isinstance(pct, bool) or not isinstance(pct, (int, float)) or not 0 <= pct <= 100:
        return "stale"
    if q.get("source") in OFFICIAL_SOURCES:
        max_age = min(max_age, OFFICIAL_MAX_AGE_SECONDS)
    synced = parse_timestamp(q.get("synced_at"))
    if synced is None or not 0 <= (now - synced).total_seconds() < max_age:
        return "stale"
    # The tightest window can change on *any* reset. Require a new complete sample.
    windows = q.get("windows", [])
    if not _before_reset(q, now) or not isinstance(windows, list):
        return "stale"
    if any(not isinstance(w, dict) or not _before_reset(w, now) for w in windows):
        return "stale"
    return "demo" if q.get("source") == "demo" else "live"


def effective_quotas(
    quotas: dict[str, Any],
    config: dict[str, Any],
    now: dt.datetime | None = None,
) -> dict[str, Any]:
    """Project stored samples without changing the last successful reading on disk."""
    now = now or dt.datetime.now(dt.timezone.utc)
    max_age = int(config.get("routing", {}).get("quota_stale_after_seconds", 21600))
    projected = {}
    for role in ROLE_IDS:
        raw = quotas.get(role)
        q = copy.deepcopy(raw) if isinstance(raw, dict) else {}
        q["reliability"] = _reliability(q, now, max_age)
        if q["reliability"] in ("stale", "unconfigured"):
            q.update(remaining_pct=None, burn_rate_pct_per_h=None, eta_minutes=None, windows=[])
        projected[role] = q
    return projected
