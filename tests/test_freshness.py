"""A displayed quota, a routing decision and a reserved gate share one expiry policy."""

import copy
import datetime as dt
import tempfile
import unittest
from pathlib import Path

from tribody.config import ROLE_IDS
from tribody.demo import build_demo_snapshot
from tribody.freshness import effective_quotas
from tribody.orbit import project_orbit
from tribody.routing import evaluate_gate_budget, evaluate_routing, reserve_advisor_gate
from tribody.store import TriBodyStore

NOW = dt.datetime(2026, 12, 12, 2, tzinfo=dt.timezone.utc)


def stamp(offset=0):
    return (NOW + dt.timedelta(seconds=offset)).isoformat().replace("+00:00", "Z")


class QuotaFreshnessTests(unittest.TestCase):
    def test_stale_high_and_low_cannot_affect_routing_gates_or_orbit(self):
        for pct in (5, 95):
            for reason in ({"synced_at": stamp(-21600)}, {"resets_at": stamp(-1)}, {"resets_at": stamp()}):
                with self.subTest(pct=pct, reason=reason):
                    entry = dict(remaining_pct=pct, synced_at=stamp(), burn_rate_pct_per_h=1,
                                 eta_minutes=14, windows=[{"remaining_pct": pct}])
                    entry.update(reason)
                    quotas = {role: entry for role in ROLE_IDS}
                    raw = copy.deepcopy(quotas)
                    projected = effective_quotas(quotas, {}, NOW)
                    self.assertEqual(quotas, raw)
                    self.assertEqual(effective_quotas(projected, {}, NOW), projected)
                    for q in projected.values():
                        self.assertEqual(q["reliability"], "stale")
                        self.assertEqual(q["synced_at"], entry["synced_at"])
                        self.assertEqual(q["windows"], [])
                        for key in ("remaining_pct", "burn_rate_pct_per_h", "eta_minutes"):
                            self.assertIsNone(q[key])
                    budget = evaluate_gate_budget(quotas, [], {}, NOW)
                    self.assertEqual((budget["mode"], budget["limit"]), ("unknown_quota", 2))
                    route = evaluate_routing(quotas, [], {}, NOW)
                    self.assertEqual(route["gate_budget"], budget)
                    self.assertEqual(route["tier"], "unknown_conservative")
                    for node in project_orbit({"quotas": quotas}, now=NOW)["nodes"]:
                        self.assertEqual(node["reliability"], "stale")
                        self.assertIsNone(node["remaining_pct"])
                        self.assertEqual(node["pressure"], "unknown")

    def test_missing_bad_or_future_times_do_not_override_unknown(self):
        for stamp_key in ("synced_at", "resets_at"):
            for bad in ("", 12, "bad", "2026-12-12", "2026-12-12T10:00:00"):
                with self.subTest(stamp_key=stamp_key, bad=bad):
                    q = {"remaining_pct": 95, "synced_at": stamp(), stamp_key: bad}
                    self.assertIsNone(effective_quotas({"hub": q}, {}, NOW)["hub"]["remaining_pct"])
        for invalid in (None, stamp(1)):
            q = {"remaining_pct": 15, "synced_at": invalid}
            self.assertIsNone(effective_quotas({"hub": q}, {}, NOW)["hub"]["remaining_pct"])
        for pct in (False, -1, 101, float("nan"), float("inf"), "34"):
            q = {"remaining_pct": pct, "synced_at": stamp()}
            self.assertIsNone(effective_quotas({"hub": q}, {}, NOW)["hub"]["remaining_pct"])
        self.assertEqual(effective_quotas({}, {}, NOW)["hub"]["reliability"], "unconfigured")

    def test_windows_and_legacy_configured_ages(self):
        q = {"remaining_pct": 0, "synced_at": stamp(-299), "resets_at": stamp(120),
             "windows": [{"remaining_pct": 0, "resets_at": stamp(120)},
                         {"remaining_pct": 98, "resets_at": None}]}
        for source in ("agy_gemini", "agy_shared", "codex", "claude_code"):
            with self.subTest(source=source):
                raw = {"executor": dict(q, source=source)}
                projected = effective_quotas(raw, {}, NOW)
                self.assertEqual(projected["executor"]["remaining_pct"], 0)
                self.assertEqual(projected["executor"]["reliability"], "live")
                self.assertIsNot(projected["executor"]["windows"], q["windows"])
                self.assertEqual(evaluate_routing(raw, [], {}, NOW)["tier"], "executor_recovery")
                self.assertEqual(project_orbit({"quotas": raw}, NOW)["nodes"][1]["windows"], q["windows"])
                self.assertIsNone(effective_quotas(raw, {}, NOW + dt.timedelta(seconds=1))["executor"]["remaining_pct"])
                cfg = {"routing": {"quota_stale_after_seconds": 100}}
                self.assertIsNone(effective_quotas(raw, cfg, NOW)["executor"]["remaining_pct"])
        q["source"] = "codex"
        q["windows"][1]["resets_at"] = "2026-12-12T10:00:00+08:00"
        self.assertIsNone(effective_quotas({"executor": q}, {}, NOW)["executor"]["remaining_pct"])
        q = {"remaining_pct": 100, "synced_at": stamp(-21599), "source": "manual"}
        self.assertEqual(effective_quotas({"hub": q}, {}, NOW)["hub"]["remaining_pct"], 100)
        cfg = {"routing": {"quota_stale_after_seconds": 1800}}
        self.assertIsNone(effective_quotas({"hub": q}, cfg, NOW)["hub"]["remaining_pct"])

    def test_stale_advisor_reservations_use_unknown_budget_without_changing_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = TriBodyStore(Path(tmp))
            store.set_quota("advisor", 5, resets_at="2000-01-01T00:00:00Z")
            original = store.quotas_path.read_bytes()
            for i, expected in enumerate((True, True, False)):
                result = reserve_advisor_gate(store, str(i), "major_plan_fork")
                self.assertEqual(result["allowed"], expected)
                self.assertEqual(result["budget"]["mode"], "unknown_quota")
            self.assertEqual(store.quotas_path.read_bytes(), original)

    def test_demo_uses_its_own_clock(self):
        snapshot = build_demo_snapshot({}, now_ts=1600000000)
        for node in project_orbit(snapshot, now=NOW)["nodes"]:
            self.assertEqual(node["reliability"], "demo")
            self.assertIsNotNone(node["remaining_pct"])
