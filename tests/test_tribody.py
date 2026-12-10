"""Unit tests for TriBody routing, gate ledger, inbox collector, orbit projection, verification, and server API."""

from __future__ import annotations

import datetime as dt
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from tribody.collectors import InboxCollector, collect_local_sessions_metadata
from tribody.config import load_config
from tribody.demo import build_demo_snapshot, build_demo_tokens
from tribody.executor import dispatch_to_executor
from tribody.orbit import project_orbit
from tribody.routing import evaluate_routing, reserve_advisor_gate
from tribody.server import TriBodyApp, make_handler
from tribody.store import TriBodyStore
from tribody.verify import create_receipt, verify_receipt


class TriBodyCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.store = TriBodyStore(self.data_dir)
        self.config = load_config(self.data_dir)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dynamic_routing_tiers(self) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        iso = now.isoformat().replace("+00:00", "Z")

        q = {
            "hub": {"remaining_pct": 80.0, "synced_at": iso},
            "executor": {"remaining_pct": 70.0, "synced_at": iso},
            "advisor": {"remaining_pct": 60.0, "synced_at": iso},
        }
        r = evaluate_routing(q, [], self.config, now=now)
        self.assertEqual(r["tier"], "standard_3track")
        self.assertEqual(r["gate_budget"]["limit"], 3)

        q["executor"]["remaining_pct"] = 12.0
        r2 = evaluate_routing(q, [], self.config, now=now)
        self.assertEqual(r2["tier"], "executor_recovery")

        q["executor"]["remaining_pct"] = 65.0
        q["hub"]["remaining_pct"] = 18.0
        r3 = evaluate_routing(q, [], self.config, now=now)
        self.assertEqual(r3["tier"], "advisor_thin_hub")

        q["advisor"]["remaining_pct"] = 22.0
        r4 = evaluate_routing(q, [], self.config, now=now)
        self.assertEqual(r4["tier"], "hub_thin_breaker")
        self.assertEqual(r4["gate_budget"]["limit"], 0)

    def test_advisor_gate_idempotency_and_cap(self) -> None:
        self.store.set_quota("advisor", remaining_pct=85.0)
        r1 = reserve_advisor_gate(self.store, "ev-1", "visual_or_tone", "Check dark theme")
        self.assertTrue(r1["allowed"])
        self.assertEqual(r1["budget"]["remaining"], 2)

        dup = reserve_advisor_gate(self.store, "ev-1", "visual_or_tone")
        self.assertFalse(dup["allowed"])
        self.assertEqual(dup["code"], "duplicate_event_id")

        self.assertTrue(reserve_advisor_gate(self.store, "ev-2", "major_plan_fork")["allowed"])
        self.assertTrue(reserve_advisor_gate(self.store, "ev-3", "rework_arbitration")["allowed"])

        r4 = reserve_advisor_gate(self.store, "ev-4", "visual_or_tone")
        self.assertFalse(r4["allowed"])
        self.assertEqual(r4["code"], "budget_exhausted")

    def test_orbit_projection_includes_satellites_links_and_resets(self) -> None:
        snap = build_demo_snapshot(self.config)
        orbit = project_orbit(snap)
        self.assertTrue(orbit["is_demo"])
        self.assertEqual(len(orbit["nodes"]), 3)
        by_id = {n["id"]: n for n in orbit["nodes"]}
        self.assertGreaterEqual(by_id["executor"]["concurrent"], 2)
        self.assertIsNotNone(by_id["hub"]["resets_at"])
        self.assertTrue(any(l["source"] == "hub" and l["target"] == "executor" and l["active"] for l in orbit["links"]))

        tokens = build_demo_tokens(14)
        self.assertEqual(len(tokens["series"]), 14)
        self.assertAlmostEqual(sum(tokens["shares"].values()), 1.0, places=5)

    def test_zero_permission_inbox_collector(self) -> None:
        inbox = InboxCollector(self.store)
        event_file = self.data_dir / "inbox" / "01-batch.json"
        event_file.write_text(json.dumps([
            {"type": "quota", "role": "executor", "remaining_pct": 55.5, "burn_rate_pct_per_h": 6.1},
            {"type": "session", "session_id": "S-INBOX", "role": "executor", "label": "Inbox worker", "status": "running"},
            {"type": "dispatch", "source": "hub", "target": "executor", "summary": "Inbox dispatch", "status": "active"},
            {"type": "task", "title": "Inbox tracked task", "owner": "executor", "stage": "execute", "progress": 72},
        ]), encoding="utf-8")

        applied = inbox.poll(min_interval_sec=0)
        self.assertEqual(applied, 4)
        self.assertFalse(event_file.exists())
        self.assertEqual(self.store.get_quotas()["executor"]["remaining_pct"], 55.5)
        self.assertEqual(len(self.store.get_tasks()), 1)
        self.assertEqual(self.store.get_tasks()[0]["progress"], 72)

    def test_deterministic_receipt_verification(self) -> None:
        ws = self.data_dir / "sample_repo"
        ws.mkdir()
        (ws / "test_ok.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n def test_a(self): self.assertEqual(2+2, 4)\n",
            encoding="utf-8",
        )
        receipt_path = self.data_dir / "receipt.json"
        create_receipt(
            workspace=ws,
            task_id="T-VERIFY",
            commands=["python3 -m unittest discover -s ."],
            output_path=receipt_path,
        )
        verdict = verify_receipt(receipt_path)
        self.assertEqual(verdict["verdict"], "PASS")
        self.assertTrue(verdict["hash_matches_before"])
        self.assertTrue(verdict["clean_tree_after"])

        (ws / "test_ok.py").write_text("# modified\n", encoding="utf-8")
        verdict2 = verify_receipt(receipt_path)
        self.assertEqual(verdict2["verdict"], "FAIL")
        self.assertFalse(verdict2["hash_matches_before"])

    def test_windows_powershell_scripts_array_safety(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for name in ("setup.ps1", "start.ps1"):
            txt = (root / "scripts" / name).read_text(encoding="utf-8")
            self.assertIn('$env:PYTHONUTF8 = "1"', txt)
            self.assertIn("$PyCmd = @(Resolve-Python)", txt)
            self.assertIn("$PyCmd.Count", txt)

    def test_critical_priority_override_does_not_affect_normal_tasks(self) -> None:
        now = dt.datetime.now(dt.timezone.utc)
        iso = now.isoformat().replace("+00:00", "Z")
        q = {
            "hub": {"remaining_pct": 75.0, "synced_at": iso},
            "executor": {"remaining_pct": 65.0, "synced_at": iso},
            "advisor": {"remaining_pct": 15.0, "synced_at": iso},  # below 30% breaker
        }
        # Normal task: circuit breaker holds, no forced consult
        r_norm = evaluate_routing(q, [], self.config, now=now, priority="normal")
        self.assertFalse(r_norm["must_consult"])
        self.assertFalse(r_norm["override"])
        self.assertIsNone(r_norm["consult_target"])

        # Critical priority: forces Advisor consultation with override=True
        r_crit = evaluate_routing(q, [], self.config, now=now, priority="critical")
        self.assertTrue(r_crit["must_consult"])
        self.assertTrue(r_crit["override"])
        self.assertEqual(r_crit["consult_target"], "advisor")
        self.assertEqual(r_crit["required_gate"], "major_plan_fork")

        # Gate reservation: blocked normally under breaker, allowed with override=True and logged transparently
        self.store.set_quota("advisor", remaining_pct=15.0)
        blocked = reserve_advisor_gate(self.store, "ev-brk-1", "major_plan_fork", "Normal attempt")
        self.assertFalse(blocked["allowed"])
        allowed = reserve_advisor_gate(self.store, "ev-brk-2", "major_plan_fork", "Critical project", override=True)
        self.assertTrue(allowed["allowed"])
        self.assertTrue(allowed["override"])
        self.assertTrue(allowed["record"]["override"])

    def test_executor_dry_run_real_fake_codex_and_missing_binary(self) -> None:
        import os
        import stat
        ws = self.data_dir / "ws"
        ws.mkdir()
        (ws / "test_demo.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n def test_ok(self): self.assertTrue(True)\n",
            encoding="utf-8",
        )

        # Dry-run by default: does not execute
        dry = dispatch_to_executor(self.store, "codex", "Say hi", workspace=ws, execute=False)
        self.assertTrue(dry["ok"])
        self.assertTrue(dry["dry_run"])

        # Missing binary returns ok=False with actionable hint
        old_path = os.environ.get("PATH", "")
        try:
            os.environ["PATH"] = str(self.data_dir / "empty_bin")
            miss = dispatch_to_executor(self.store, "codex", "Say hi", workspace=ws, execute=True, wait=True)
            self.assertFalse(miss["ok"])
            self.assertEqual(miss["state"], "binary_not_found")

            # Fake codex executable on PATH -> full state chain + SHA-256 verification PASS
            fake_bin = self.data_dir / "fake_bin"
            fake_bin.mkdir()
            fake_codex = fake_bin / "codex"
            fake_codex.write_text("#!/bin/sh\necho 'fake codex completed'\nexit 0\n", encoding="utf-8")
            fake_codex.chmod(fake_codex.stat().st_mode | stat.S_IEXEC)
            os.environ["PATH"] = f"{fake_bin}{os.pathsep}{old_path}"

            res = dispatch_to_executor(
                self.store,
                "codex",
                "Run smoke task",
                workspace=ws,
                execute=True,
                wait=True,
                verify_commands=["python -m unittest discover -s ."],
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["states"], ["queued", "running", "done_unverified", "verified"])
            self.assertEqual(res["verification"]["verdict"], "PASS")
            self.assertTrue((self.data_dir / res["log_file"]).exists())
            dispatches = self.store.get_dispatches(limit=5)
            self.assertTrue(any(d["kind"] == "dispatch" for d in dispatches))
            self.assertTrue(any(d["kind"] == "receipt" and d["status"] == "verified" for d in dispatches))
        finally:
            os.environ["PATH"] = old_path

    def test_metadata_collector_opt_in_and_zero_home_path_leak(self) -> None:
        sample_dir = self.data_dir / "fake_sessions"
        sample_dir.mkdir()
        (sample_dir / "rollout-a.jsonl").write_text('{"secret_text": "NEVER_READ_THIS"}\n', encoding="utf-8")
        (sample_dir / "rollout-b.jsonl").write_text('{"secret_text": "NEVER_READ_THIS"}\n', encoding="utf-8")

        # Disabled by default -> zero reads, zero satellites
        off = collect_local_sessions_metadata(self.store, sessions_dir=sample_dir)
        self.assertFalse(off["enabled"])
        self.assertFalse(off["scanned"])
        self.assertEqual(off["active_count"], 0)

        # Explicitly enabled -> counts metadata only, leaks zero filesystem paths or file contents
        on = collect_local_sessions_metadata(self.store, enabled_override=True, sessions_dir=sample_dir)
        self.assertTrue(on["enabled"])
        self.assertEqual(on["active_count"], 2)
        dumped = json.dumps(on, ensure_ascii=False)
        self.assertNotIn(str(Path.home()), dumped)
        self.assertNotIn("NEVER_READ_THIS", dumped)
        self.assertNotIn("rollout-a", dumped)

    def test_read_only_lan_blocks_non_loopback_post(self) -> None:
        app = TriBodyApp(self.data_dir, demo_mode=False, listen_host="0.0.0.0", listen_port=8765, read_only_lan=True)
        handler_cls = make_handler(app)
        # Simulate non-loopback client check directly
        dummy = object.__new__(handler_cls)
        dummy.client_address = ("192.168.1.50", 54321)
        self.assertFalse(dummy._is_loopback())
        dummy.client_address = ("127.0.0.1", 54321)
        self.assertTrue(dummy._is_loopback())

    def test_http_server_endpoints_and_pwa_assets(self) -> None:
        app = TriBodyApp(self.data_dir, demo_mode=False, listen_host="0.0.0.0", listen_port=8765, read_only_lan=True)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        base = f"http://127.0.0.1:{port}"
        try:
            with urllib.request.urlopen(f"{base}/api/health", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode())
                self.assertTrue(body["ok"])
                self.assertFalse(body["read_only_client"])

            with urllib.request.urlopen(f"{base}/api/remote-info", timeout=5) as resp:
                info = json.loads(resp.read().decode())
                self.assertTrue(info["lan_enabled"])
                self.assertTrue(info["read_only_lan"])

            with urllib.request.urlopen(f"{base}/manifest.webmanifest", timeout=5) as resp:
                manifest = json.loads(resp.read().decode())
                self.assertEqual(manifest["display"], "standalone")

            with urllib.request.urlopen(f"{base}/icon-512.png", timeout=5) as resp:
                self.assertGreater(len(resp.read()), 10_000)

            req = urllib.request.Request(
                f"{base}/api/decisions",
                data=json.dumps({"question": "Pick theme?", "options": ["Dark", "Light"], "recommended": "Dark"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                dec = json.loads(resp.read().decode())["decision"]
                self.assertEqual(dec["status"], "pending")

            req2 = urllib.request.Request(
                f"{base}/api/decisions/resolve",
                data=json.dumps({"decision_id": dec["decision_id"], "chosen": "Dark"}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req2, timeout=5) as resp:
                resolved = json.loads(resp.read().decode())["decision"]
                self.assertEqual(resolved["status"], "resolved")
                self.assertEqual(resolved["chosen"], "Dark")
        finally:
            server.shutdown()
            server.server_close()

    def test_orbit_renderer_power_and_gpu_guardrails(self) -> None:
        import re

        root = Path(__file__).resolve().parent.parent
        orbit_js = (root / "web" / "orbit.js").read_text(encoding="utf-8")
        orbit_code = re.sub(r"/\*[\s\S]*?\*/|//[^\n]*", "", orbit_js)
        styles_css = (root / "web" / "styles.css").read_text(encoding="utf-8")
        cockpit_js = (root / "web" / "cockpit.js").read_text(encoding="utf-8")
        orbit_html = (root / "web" / "orbit.html").read_text(encoding="utf-8")
        widget_js = (root / "web" / "widget.js").read_text(encoding="utf-8")

        # Never regress to per-segment evenodd stencil clipping or per-frame layout reads
        self.assertNotIn("clip('evenodd')", orbit_code)
        self.assertNotIn('clip("evenodd")', orbit_code)
        self.assertIn("IntersectionObserver", orbit_code)
        self.assertIn("targetFrameMs", orbit_code)
        self.assertIn("measureNodeSizes", orbit_code)

        # Avoid live backdrop-filter blur on moving planet labels over the animated canvas
        node_btn_start = styles_css.index(".orbit-nodes button {")
        node_btn_block = styles_css[node_btn_start:styles_css.index("}", node_btn_start)]
        self.assertNotIn("backdrop-filter", node_btn_block)

        # Pause background polling while tab is hidden
        for src in (cockpit_js, orbit_html, widget_js):
            self.assertIn("visibilitychange", src)
            self.assertIn("document.hidden", src)


if __name__ == "__main__":
    unittest.main()
