"""Synthetic subscription data and subprocesses only. No account or CLI required."""

from __future__ import annotations

import json
import os
import sys
import unittest
from unittest.mock import patch

from tribody import official_quota as quota


def agy_payload(*groups: dict) -> dict:
    return {"status": "SUCCESS", "command": {"data": {"groups": list(groups)}}}


class QuotaReaderTests(unittest.TestCase):
    def test_agy_separate_pools_with_zero_and_missing_reset(self):
        payload = agy_payload(
            {"name": "Gemini", "buckets": [
                {"id": "gemini-5h", "remaining_fraction": .8375, "reset_time": "2032-01-01T08:00:00+08:00"},
                {"window": "weekly", "remaining_fraction": 0}]},
            {"name": "Claude / GPT", "buckets": [
                {"window": "5h", "remaining_fraction": .38},
                {"id": "3p-weekly", "remaining_fraction": .92}]},
            {"name": "Other", "buckets": [{"window": "5h", "remaining_fraction": 0}]},
        )
        # Run the same pipes as the real CLI, using only a synthetic Python child.
        code = f"import sys;assert not sys.stdin.read();print('notice');print({json.dumps(payload)!r})"
        with patch.object(quota, "_command", return_value=[sys.executable, "-c", code]):
            data = quota.fetch_agy()
        self.assertEqual(set(data), {"agy_gemini", "agy_shared"})
        self.assertEqual(data["agy_gemini"]["windows"][0], {
            "remaining_pct": 83.75, "window_minutes": 300, "window_label": "5h",
            "resets_at": "2032-01-01T00:00:00Z"})
        self.assertEqual(data["agy_gemini"]["remaining_pct"], 0)
        self.assertEqual(data["agy_gemini"]["window_label"], "7d")
        self.assertEqual(data["agy_shared"]["remaining_pct"], 38)
        self.assertIsNone(data["agy_shared"]["resets_at"])

    def test_agy_invalid_data_never_invents_limits(self):
        for value in (False, None, "0", float("nan"), float("inf"), -0.1, 1.01):
            with self.subTest(value=value), self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
                quota._parse_agy(agy_payload({"name": "Gemini", "buckets": [{"remaining_fraction": value}]}))
        info = quota._parse_agy(agy_payload({"name": "Gemini", "buckets": [
            {"window": "other", "remaining_fraction": 1}]}))
        self.assertEqual(list(info), ["agy_gemini"])
        self.assertEqual(info["agy_gemini"]["window_label"], "unknown")
        self.assertIsNone(info["agy_gemini"]["resets_at"])

    def test_codex_handshake_and_weekly_only(self):
        program = """
import json, os, sys
assert not os.environ.get('OPENAI_API_KEY')
assert json.loads(input())['method'] == 'initialize'
print(json.dumps({'id': 1, 'result': {}}), flush=True)
assert json.loads(input()) == {'method': 'initialized'}
assert json.loads(input()) == {'id': 2, 'method': 'account/rateLimits/read', 'params': None}
print('diagnostic')
print(json.dumps({'method': 'some_notification'}))
print(json.dumps({'id': 2, 'result': {
    'rateLimits': {'primary': {'usedPercent': 100}},
    'rateLimitsByLimitId': {'codex': {'primary': None, 'secondary': {
        'usedPercent': 73.25, 'windowDurationMins': 10080, 'resetsAt': 1893456000}}}}}), flush=True)
assert not sys.stdin.read()
"""
        with patch.dict(os.environ, OPENAI_API_KEY="dummy"), patch.object(
                quota, "_command", return_value=[sys.executable, "-c", program]):
            data = quota.fetch_codex()
        self.assertEqual(data["remaining_pct"], 26.75)
        self.assertEqual(data["window_label"], "7d")
        self.assertEqual(data["resets_at"], "2030-01-01T00:00:00Z")
        self.assertEqual(len(data["windows"]), 1)

    def test_codex_exhausted_invalid_and_missing(self):
        data = quota._parse_codex({"rateLimits": {
            "primary": {"usedPercent": 0, "windowDurationMins": 300},
            "secondary": {"usedPercent": 100, "windowDurationMins": 10080}}})
        self.assertEqual([w["remaining_pct"] for w in data["windows"]], [100, 0])
        self.assertEqual(data["remaining_pct"], 0)
        for used in (True, False, None, -0.1, "0", 101, float("nan")):
            with self.subTest(used=used), self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
                quota._parse_codex({"rateLimits": {"primary": {"usedPercent": used}}})
        with self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
            quota._parse_codex({"rateLimits": {"limitId": "other", "primary": {"usedPercent": 1}}})
        with self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
            quota._parse_codex({"rateLimitsByLimitId": {"other": {"primary": {"usedPercent": 1}}}})

    def test_claude_uses_subscription_windows_only(self):
        data = quota.parse_claude_statusline({
            "context_window": {"used_percentage": 100},
            "rate_limits": {"five_hour": {"used_percentage": 29.55, "resets_at": 1893456000},
                            "seven_day": {"used_percentage": 0}}})
        self.assertEqual(data["remaining_pct"], 70.45)
        self.assertEqual(data["window_label"], "5h")
        self.assertEqual(data["resets_at"], "2030-01-01T00:00:00Z")
        self.assertEqual(data["windows"][1]["remaining_pct"], 100)
        for bad in ({"context_window": {"used_percentage": 98}}, {"rate_limits": {}},
                    {"rate_limits": {"five_hour": {"used_percentage": True}}}):
            with self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
                quota.parse_claude_statusline(bad)

    def test_invalid_window_does_not_raise_available_quota(self):
        for reset in ("invalid", "2099-01-01T00:00:00", False, float("nan"), {}, []):
            with self.subTest(reset=reset):
                pools = quota._parse_agy(agy_payload(
                    {"name": "Gemini", "buckets": [{"remaining_fraction": 1},
                                                   {"remaining_fraction": 0, "reset_time": reset}]},
                    {"name": "Claude / GPT", "buckets": [{"remaining_fraction": .5}]}))
                self.assertEqual(set(pools), {"agy_shared"})
                with self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
                    quota._parse_codex({"rateLimits": {"primary": {"usedPercent": 1},
                                                       "secondary": {"usedPercent": 99, "resetsAt": reset}}})
                with self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
                    quota.parse_claude_statusline({"rate_limits": {
                        "five_hour": {"used_percentage": 0},
                        "seven_day": {"used_percentage": 80, "resets_at": reset}}})
        with self.assertRaisesRegex(quota.QuotaError, "^invalid$"):
            quota._parse_codex({"rateLimits": {"primary": {"usedPercent": 1}, "secondary": {"usedPercent": None}}})

    def test_failures_are_sanitized(self):
        with patch.dict(os.environ, PATH=""), self.assertRaisesRegex(quota.QuotaError, "^missing$"):
            quota.fetch_agy()
        for fetch, program, code in (
            (quota.fetch_agy, "print('private text')", "invalid"),
            (quota.fetch_agy, "print('not logged in: private text'); exit(1)", "login"),
            (quota.fetch_codex, "input(); print('{\"id\":1,\"error\":{\"message\":\"unauthorized: private text\"}}')", "login"),
            (quota.fetch_codex, "input();print('private text')", "unavailable"),
        ):
            with self.subTest(code=code), patch.object(quota, "_command", return_value=[sys.executable, "-c", program]):
                with self.assertRaisesRegex(quota.QuotaError, f"^{code}$"):
                    fetch()

    def test_timeout_reaps_cli(self):
        children = []
        popen = quota.subprocess.Popen

        def spawn(*args, **kwargs):
            child = popen(*args, **kwargs)
            children.append(child)
            return child

        args = [sys.executable, "-c", "import time;time.sleep(30)"]
        with patch.object(quota, "_command", return_value=args), patch.object(
                quota.subprocess, "Popen", side_effect=spawn):
            with self.assertRaisesRegex(quota.QuotaError, "^timeout$"):
                quota.fetch_codex(timeout=.1)
        self.assertIsNotNone(children[0].poll())
        self.assertTrue(children[0].stdin.closed and children[0].stdout.closed)


if __name__ == "__main__":
    unittest.main()
