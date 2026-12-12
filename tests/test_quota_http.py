"""Local controls and the demo boundary, without running provider commands."""

import http.client
import json
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tribody.server import TriBodyApp, make_handler


class QuotaHTTPTests(unittest.TestCase):
    def setUp(self):
        data = tempfile.TemporaryDirectory()
        self.addCleanup(data.cleanup)
        self.app = TriBodyApp(Path(data.name))
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.port = server.server_port
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(self.app.quota_sync.set_demo, True)

    def post(self, path, body, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json", **headers})
            res = conn.getresponse()
            return res.status, json.loads(res.read())
        finally:
            conn.close()

    def test_sync_requires_local_control(self):
        path = "/api/quota-sync"
        with patch.object(self.app.quota_sync, "configure") as configure:
            for headers in ({"Host": "external.invalid"}, {"Origin": "https://external.invalid"},
                            {"Content-Type": "text/plain"}):
                self.assertEqual(self.post(path, {"enabled": True}, **headers)[0], 403)
            self.assertEqual(self.post(path, {"enabled": "false"})[0], 400)
            configure.assert_not_called()
            origin = f"http://127.0.0.1:{self.port}"
            self.assertEqual(self.post(path, {"enabled": True}, Origin=origin)[0], 200)
            configure.assert_called_once_with(True)

    def test_demo_cannot_write_or_restart_sync(self):
        self.post("/api/demo/toggle", {"enabled": True})
        with patch.object(self.app.quota_sync, "configure") as configure:
            for path in ("/api/quotas", "/api/quota-sync", "/api/config", "/api/tasks"):
                status, _ = self.post(path, {"enabled": True, "role": "hub", "remaining_pct": 32.1})
                self.assertEqual(status, 409)
            configure.assert_not_called()
        self.assertFalse(self.app.store.quotas_path.exists())
        self.assertTrue(self.app.snapshot()["is_demo"])

    def test_saving_roles_preserves_custom_settings(self):
        self.post("/api/config", {"routing": {"quota_stale_after_seconds": 3600}})
        self.post("/api/config", {"roles": {"advisor": {"quota_source": "claude_code"}}})
        snapshot = self.app.snapshot()
        self.assertEqual(snapshot["config"]["routing"]["quota_stale_after_seconds"], 3600)
        self.assertEqual(snapshot["quota_sync"]["sources"]["advisor"], "claude_code")
