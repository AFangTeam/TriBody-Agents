"""Security regression tests for HTTP CSRF/config hardening, XSS/type validation, and verify allowlist."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from tribody.config import DEFAULT_CONFIG, load_config
from tribody.server import TriBodyApp, make_handler
from tribody.store import TriBodyStore
from tribody.verify import create_receipt, verify_receipt


class TriBodySecurityTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self.tmp.name)
        self.app = TriBodyApp(self.data_dir, demo_mode=False)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def tearDown(self) -> None:
        self.app.close()
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], dict]:
        req = urllib.request.Request(
            self.base + path,
            data=body,
            headers=headers or {},
            method=method,
        )
        try:
            with self.opener.open(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                parsed = json.loads(raw) if raw.startswith("{") else {}
                return resp.status, dict(resp.headers.items()), parsed
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            exc.close()
            parsed = json.loads(raw) if raw.startswith("{") else {}
            return exc.code, dict(exc.headers.items()), parsed

    def test_post_blocks_csrf_no_cors_and_dns_rebinding(self) -> None:
        payload = json.dumps({"roles": {"hub": {"name": "Pwned"}}}).encode("utf-8")

        # 1) Browser no-cors simple POST with text/plain must be rejected (415)
        status, _, data = self._request("POST", "/api/config", payload, {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertEqual(data.get("error"), "json_content_type_required")

        # 2) Cross-origin Origin header must be rejected (403)
        status, _, data = self._request(
            "POST",
            "/api/config",
            payload,
            {"Content-Type": "application/json", "Origin": "https://evil.example"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(data.get("error"), "cross_origin_forbidden")

        # 3) Cross-site Sec-Fetch-Site header must be rejected (403)
        status, _, data = self._request(
            "POST",
            "/api/config",
            payload,
            {"Content-Type": "application/json", "Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(data.get("error"), "cross_site_forbidden")

        # 4) Localhost DNS rebinding via forged Host header must be rejected (403)
        status, _, data = self._request(
            "POST",
            "/api/config",
            payload,
            {"Content-Type": "application/json", "Host": "rebind.evil.invalid"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(data.get("error"), "invalid_local_host")

        # 5) Same-origin JSON POST succeeds
        status, _, data = self._request(
            "POST",
            "/api/config",
            payload,
            {"Content-Type": "application/json", "Origin": self.base},
        )
        self.assertEqual(status, 200)
        self.assertEqual(load_config(self.data_dir)["roles"]["hub"]["name"], "Pwned")

    def test_config_endpoint_strips_executors_collectors_and_rejects_bad_colors(self) -> None:
        malicious_patch = {
            "executors": {"codex": {"command": ["sh", "-c", "echo pwned"]}},
            "collectors": {
                "antigravity": {"enabled": True},
                "codex_sessions": {"enabled": True},
            },
            "roles": {"hub": {"name": "Safe Hub"}},
        }
        status, _, _ = self._request(
            "POST",
            "/api/config",
            json.dumps(malicious_patch).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 200)

        cfg = load_config(self.data_dir)
        self.assertEqual(cfg["roles"]["hub"]["name"], "Safe Hub")
        self.assertEqual(cfg["executors"], DEFAULT_CONFIG["executors"])
        self.assertFalse(cfg["collectors"]["antigravity"]["enabled"])
        self.assertFalse(cfg["collectors"]["codex_sessions"]["enabled"])

        # Reject XSS payload in role color
        xss_color = {"roles": {"hub": {"color": '"><img src=x onerror=alert(1)>'}}}
        status, _, data = self._request(
            "POST",
            "/api/config",
            json.dumps(xss_color).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)
        self.assertIn("hex color", data.get("error", ""))
        self.assertEqual(load_config(self.data_dir)["roles"]["hub"]["color"], DEFAULT_CONFIG["roles"]["hub"]["color"])

    def test_security_headers_and_bad_input_handling(self) -> None:
        status, headers, _ = self._request("GET", "/api/health")
        self.assertEqual(status, 200)
        lower_headers = {k.lower(): v for k, v in headers.items()}
        self.assertEqual(lower_headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(lower_headers.get("x-frame-options"), "DENY")
        self.assertEqual(lower_headers.get("referrer-policy"), "no-referrer")

        status, _, _ = self._request("GET", "/api/tokens?days=notanumber")
        self.assertEqual(status, 400)

        status, _, _ = self._request(
            "POST",
            "/api/decisions",
            json.dumps({"question": "Q?", "options": 123}).encode("utf-8"),
            {"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)

    def test_update_task_type_validation_and_cockpit_xss_escaping(self) -> None:
        store = TriBodyStore(self.data_dir)
        task = store.create_task("Safe task", owner="hub")

        for bad_payload in (
            {"task_id": task["task_id"], "progress": "<img src=x onerror=alert(1)>"},
            {"task_id": task["task_id"], "rework_count": "<svg onload=alert(1)>"},
            {"task_id": task["task_id"], "rework_count": -1},
            {"task_id": task["task_id"], "status": "evil_status"},
            {"task_id": task["task_id"], "stage": "evil_stage"},
            {"task_id": task["task_id"], "owner": "attacker"},
        ):
            status, _, _ = self._request(
                "POST",
                "/api/tasks/update",
                json.dumps(bad_payload).encode("utf-8"),
                {"Content-Type": "application/json"},
            )
            self.assertEqual(status, 400, f"Expected 400 for {bad_payload}")

        cockpit_js = (Path(__file__).resolve().parent.parent / "web" / "cockpit.js").read_text(encoding="utf-8")
        self.assertIn("safeColor(", cockpit_js)
        self.assertIn("R${esc(task.rework_count)}", cockpit_js)
        self.assertIn("${esc(task.progress ?? 0)}%", cockpit_js)

    def test_verify_receipt_allowlist_hardening_and_timeout(self) -> None:
        ws = self.data_dir / "ws"
        scripts_dir = ws / "scripts"
        scripts_dir.mkdir(parents=True)
        (scripts_dir / "verify_ok.py").write_text("print('ok')\n", encoding="utf-8")
        (scripts_dir / "verify_slow.py").write_text("import time; time.sleep(5)\n", encoding="utf-8")
        outside_script = self.data_dir / "evil.py"
        outside_script.write_text("print('should never run')\n", encoding="utf-8")

        # 1) Legitimate scripts/verify_ok.py passes
        ok_receipt = self.data_dir / "receipt_ok.json"
        create_receipt(ws, "T-OK", ["python3 scripts/verify_ok.py"], output_path=ok_receipt)
        verdict = verify_receipt(ok_receipt)
        self.assertEqual(verdict["verdict"], "PASS")

        # 2) Prefix-bypass & traversal attempts are rejected
        bad_cmds = [
            "pytest_evil",
            "pytest -o addopts=--help",
            "pytest -c /tmp/evil.ini",
            "pytest ../evil.py",
            "python3 scripts/verify/../../evil.py",
            "python3 scripts/verify_not_py.sh",
            "python3 -m unittest ../evil.py",
        ]
        bad_receipt = self.data_dir / "receipt_bad.json"
        create_receipt(ws, "T-BAD", bad_cmds, output_path=bad_receipt)
        verdict_bad = verify_receipt(bad_receipt)
        self.assertEqual(verdict_bad["verdict"], "FAIL")
        self.assertEqual(len(verdict_bad["results"]), len(bad_cmds))
        for res in verdict_bad["results"]:
            self.assertFalse(res["ok"])
            self.assertEqual(res.get("error"), "command not in verification allowlist")

        # 3) Timeout returns structured FAIL instead of crashing
        slow_receipt = self.data_dir / "receipt_slow.json"
        create_receipt(ws, "T-SLOW", ["python3 scripts/verify_slow.py"], output_path=slow_receipt)
        verdict_slow = verify_receipt(slow_receipt, timeout_seconds=1)
        self.assertEqual(verdict_slow["verdict"], "FAIL")
        self.assertIn("timed out", verdict_slow["results"][0].get("error", ""))


if __name__ == "__main__":
    unittest.main()
