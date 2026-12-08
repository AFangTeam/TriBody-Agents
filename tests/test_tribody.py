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

from tribody.collectors import InboxCollector
from tribody.config import load_config
from tribody.demo import build_demo_snapshot, build_demo_tokens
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


if __name__ == "__main__":
    unittest.main()
