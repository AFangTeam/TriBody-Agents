"""Isolated tests for provider selection, cache precedence and background refresh."""

import datetime as dt
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from tribody import quota_sync as sync
from tribody.store import TriBodyStore


class QuotaSyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = TriBodyStore(self.root)
        self.config = self.store.get_config()
        for name in ("fetch_agy", "fetch_codex"):
            mock = patch.object(sync, name)
            setattr(self, name, mock.start())
            self.addCleanup(mock.stop)
        self.fetch_agy.return_value = {"agy_gemini": {"remaining_pct": 81},
                                       "agy_shared": {"remaining_pct": 25}}
        self.fetch_codex.return_value = {"remaining_pct": 0}

    def refresh(self):
        result = sync.sample(self.config)
        sync.publish_sample(self.root, result)
        return result

    def test_independent_failures_do_not_resurrect_previous_values(self):
        self.store.set_quota("executor", 77)
        self.fetch_agy.side_effect = sync.QuotaError("missing")
        self.assertEqual(self.refresh()["errors"], {"agy_gemini": "missing", "agy_shared": "missing"})
        saved = self.store.get_quotas()["executor"]
        self.assertEqual(saved["remaining_pct"], 0)
        self.fetch_agy.side_effect = None
        self.fetch_codex.side_effect = sync.QuotaError("login")
        self.assertEqual(self.refresh()["errors"], {"codex": "login"})
        current = self.store.get_quotas()
        self.assertEqual(current["hub"]["remaining_pct"], 81)
        self.assertEqual(current["advisor"]["remaining_pct"], 25)
        self.assertEqual(current["executor"]["synced_at"], saved["synced_at"])
        self.assertEqual(current["executor"]["reliability"], "stale")
        self.assertIsNone(current["executor"]["remaining_pct"])

    def test_newer_calibration_wins_and_cache_never_changes_manual_file(self):
        now = dt.datetime.now(dt.timezone.utc)
        later = now + dt.timedelta(seconds=5)

        def calibrate_during_refresh():
            self.store.set_quota("hub", 68)
            return self.fetch_agy.return_value

        self.fetch_agy.side_effect = calibrate_during_refresh
        times = [(now - dt.timedelta(seconds=5)).isoformat(), later.isoformat()]
        with patch.object(sync, "_timestamp", side_effect=times):
            self.refresh()
        self.fetch_agy.side_effect = None
        self.assertEqual(self.store.get_quotas(now=later)["hub"]["remaining_pct"], 68)
        self.store.set_quota("advisor", 44)
        before = self.store.quotas_path.read_bytes()
        self.assertIsNone(json.loads(before)["executor"]["remaining_pct"])
        with patch.object(sync, "_timestamp", return_value=later.isoformat()):
            self.refresh()
        self.assertEqual(self.store.get_quotas(now=later)["hub"]["remaining_pct"], 81)
        self.assertEqual(self.store.quotas_path.read_bytes(), before)

    def test_select_by_provider_or_explicit_source_and_skip_unused_readers(self):
        roles = self.config["roles"]
        roles["hub"]["provider"] = "  OpenAI CODEX "
        roles["executor"]["quota_source"] = "agy_shared"
        roles["advisor"]["provider"] = "custom"
        self.assertEqual(set(self.refresh()["records"]), {"codex", "agy_shared"})
        q = self.store.get_quotas(self.config)
        self.assertEqual(q["hub"]["remaining_pct"], 0)
        self.assertEqual(q["executor"]["remaining_pct"], 25)
        self.assertIsNone(q["advisor"]["remaining_pct"])
        roles["hub"]["quota_source"] = roles["executor"]["quota_source"] = "manual"
        self.assertIsNone(self.store.get_quotas(self.config)["hub"]["remaining_pct"])
        self.assertEqual(sync.sample(self.config)["records"], {})
        self.fetch_agy.assert_called_once()
        self.fetch_codex.assert_called_once()

    def test_statusline_retains_only_subscription_windows(self):
        payload = {"cwd": "private", "model": {"id": "private"}, "rate_limits": {
            "five_hour": {"used_percentage": 30, "extra": "private"},
            "seven_day": {"used_percentage": 92.25}}}
        sync.save_claude_statusline(self.root, payload)
        saved = (self.root / "claude-quota.json").read_text(encoding="utf-8")
        self.assertNotIn("private", saved)
        self.assertIsNone(self.store.get_quotas()["advisor"]["remaining_pct"])
        self.config["roles"]["advisor"]["provider"] = "Claude Code"
        row = self.store.get_quotas(self.config)["advisor"]
        self.assertEqual(row["source"], "claude_code")
        self.assertEqual(row["remaining_pct"], 7.75)
        self.assertEqual([w["window_minutes"] for w in row["windows"]], [300, 10080])
        with self.assertRaises(sync.QuotaError):
            sync.save_claude_statusline(self.root, {"context_window": {"total_input_tokens": 10}})
        stale = self.store.get_quotas(self.config)["advisor"]
        self.assertEqual(stale["synced_at"], row["synced_at"])
        self.assertEqual(stale["reliability"], "stale")
        self.assertIsNone(stale["remaining_pct"])
        self.assertEqual(stale["windows"], [])

    def test_refresh_coalesces_and_discards_late_results_on_disable_or_demo(self):
        for demo in (False, True):
            with self.subTest(demo=demo):
                started, release = threading.Event(), threading.Event()

                def slow_fetch():
                    started.set()
                    release.wait(5)
                    return self.fetch_agy.return_value

                self.fetch_agy.side_effect = slow_fetch
                self.fetch_agy.reset_mock()
                self.fetch_codex.reset_mock()
                worker = sync.QuotaSync(self.root)
                self.addCleanup(worker.set_demo, True)  # Cancel retries even after a failed assertion.
                worker.configure(True)
                thread = worker._timer
                try:
                    self.assertTrue(started.wait(5))
                    self.assertTrue(worker.status(self.config)["running"])
                    worker.configure(True)
                    worker.configure(True)
                    if demo:
                        worker.set_demo(True)
                        with self.assertRaises(ValueError):
                            worker.configure(True)
                    else:
                        worker.configure(False)
                finally:
                    release.set()
                    thread.join(5)
                self.assertFalse(thread.is_alive())
                self.assertFalse(worker.status(self.config)["running"])
                self.fetch_agy.assert_called_once()
                self.fetch_codex.assert_called_once()
                self.assertIsNone(worker.status(self.config)["checked_at"])
                self.assertIsNone(self.store.get_quotas()["hub"]["remaining_pct"])
