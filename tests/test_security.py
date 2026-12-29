"""Regression coverage for HTTP, telemetry and receipt trust boundaries."""

import json
import socket
import subprocess
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from tribody.server import TriBodyApp, make_handler
from tribody.verify import snapshot_hash, verify_receipt


class SecurityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = TriBodyApp(self.root, demo_mode=True)
        self.addCleanup(self.app.close)

    def serve(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(self.app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.host = "127.0.0.1:%d" % server.server_port

    def request(self, path, status=200, method="GET", body=None, headers=None, headers_only=False):
        conn = HTTPConnection(self.host, timeout=5)
        try:
            conn.request(method, path, body, headers or {})
            response = conn.getresponse()
            raw = response.read()
            self.assertEqual(response.status, status, raw[:200])
            self.assertEqual(response.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(response.getheader("Referrer-Policy"), "no-referrer")
            if not headers_only and response.getheader("Content-Type").startswith("application/json"):
                return json.loads(raw)
            return response.headers
        finally:
            conn.close()

    def post(self, body, status=200, path="/api/config"):
        return self.request(path, status, "POST", json.dumps(body), {"Content-Type": "application/json; charset=utf-8"})

    def test_post_security(self):
        self.serve()
        for headers, body, status in [
            ({}, None, 200), ({}, "{}", 415), ({"Content-Type": "text/plain"}, "{}", 415),
            ({"Content-Type": "text/plain"}, None, 415), ({"Host": "other.invalid"}, None, 403),
            ({"Sec-Fetch-Site": "cross-site"}, None, 403), ({"Origin": "https://other.invalid"}, None, 403),
            ({"Origin": "http://" + self.host}, None, 200), ({"Origin": "https://" + self.host}, None, 200),
            ({"Content-Length": "abc"}, None, 400),
        ]:
            with self.subTest(headers=headers, body=body):
                self.request("/api/demo/toggle", status, "POST", body, headers)

    def test_config_and_bad_inputs(self):
        self.serve()
        before = self.request("/api/config")
        result = self.post({"executors": {"bad": True}, "collectors": {"bad": True}})
        self.assertEqual(result["ignored_keys"], ["collectors", "executors"])
        self.assertEqual(result["config"], before)
        self.assertNotIn("ignored_keys", self.post({"roles": {"hub": {"color": "#123aBc"}}}))
        for key in ("color", "accent"):
            self.post({"roles": {"hub": {key: "red;display:none"}}}, 400)
        for bad in ({"roles": []}, {"roles": {"hub": 1}}, {"collectors": None}):
            self.post(bad, 400)
        self.request("/api/tokens?days=abc", 400)
        self.post({"question": "q", "options": 123}, 400, "/api/decisions")

    def test_headers(self):
        self.serve()
        for path in ("/embed/orbit", "/orbit", "/widget", "/", "/index.html", "/cockpit.js", "/api/health"):
            headers = self.request(path, headers_only=True)
            embed = path in ("/embed/orbit", "/orbit", "/widget")
            self.assertEqual(headers.get("X-Frame-Options"), None if embed else "DENY")
            self.assertEqual(headers["Content-Security-Policy"], "frame-ancestors 'self'" if embed else "frame-ancestors 'none'")

    def test_task_validation(self):
        store = self.app.store
        task = store.create_task("ok", owner="hub", stage="plan", progress=" +123 ", rework_count=1)
        self.assertEqual(task["progress"], 100)
        invalid = [("owner", "bad"), ("stage", "bad"), ("status", "bad"),
                   ("rework_count", -1), ("receipt_verified", 1)]
        invalid.extend((key, value) for key in ("progress", "rework_count")
                       for value in (True, 3.5, 3.0, "3.5", "3_0"))
        for key, value in invalid:
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    store.create_task("bad", **{key: value})
                with self.assertRaises(ValueError):
                    store.update_task(task["task_id"], **{key: value})
        updated = store.update_task(task["task_id"], owner="executor", stage="execute", status="blocked",
                                    progress=-1, rework_count="2", receipt_verified=False)
        self.assertEqual((updated["progress"], updated["rework_count"]), (0, 2))

    def test_rejected_framing_cannot_toggle_demo(self):
        self.serve()
        cases = [([("Content-Length", value)], 400) for value in ("-1", "+0", "0_0", "abc", "")]
        cases.extend([
            ([("Content-Length", "0"), ("Content-Length", "0")], 400),
            ([("Transfer-Encoding", "chunked")], 400),
            ([("Content-Length", "1048577"), ("Content-Type", "application/json")], 413),
        ])
        for headers, status in cases:
            with self.subTest(headers=headers), patch.object(self.app, "configure", wraps=self.app.configure) as write:
                conn = HTTPConnection(self.host, timeout=3)
                try:
                    conn.putrequest("POST", "/api/demo/toggle")
                    for key, value in headers:
                        conn.putheader(key, value)
                    conn.endheaders()
                    response = conn.getresponse()
                    self.assertEqual(response.status, status)
                    payload = json.loads(response.read())
                    if status == 413:
                        self.assertEqual(payload["error"], "payload_too_large")
                    self.assertEqual(conn.sock.recv(1), b"")
                    write.assert_not_called()
                    self.assertTrue(self.app.demo_mode)
                finally:
                    conn.close()

    def test_incomplete_or_invalid_body_never_toggles_demo(self):
        self.serve()
        cases = [(3, b"{}", "invalid_content_length")]
        cases.extend((len(raw), raw, "invalid_json_body") for raw in (
            b"{", b"[]", b"null", b"1", b" ", b'{"x":NaN}', b'{"x":"\xff"}'))
        for length, raw, error in cases:
            with self.subTest(raw=raw), patch.object(self.app, "configure", wraps=self.app.configure) as write:
                conn = HTTPConnection(self.host, timeout=3)
                try:
                    conn.request("POST", "/api/demo/toggle", raw, {
                        "Content-Type": "application/json", "Content-Length": str(length)})
                    if length > len(raw):
                        conn.sock.shutdown(socket.SHUT_WR)
                    response = conn.getresponse()
                    self.assertEqual(response.status, 400)
                    self.assertEqual(json.loads(response.read()), {"ok": False, "error": error})
                    self.assertEqual(conn.sock.recv(1), b"")
                    write.assert_not_called()
                    self.assertTrue(self.app.demo_mode)
                finally:
                    conn.close()
        self.request("/api/demo/toggle", method="POST")
        self.assertFalse(self.app.demo_mode)

    def test_loopback_addresses(self):
        handler = make_handler(self.app)
        client = handler.__new__(handler)
        for ip in ("127.0.0.2", "127.255.255.254", "::1", "::ffff:127.0.0.2"):
            client.client_address = (ip, 1234)
            self.assertTrue(client._is_loopback())
        client.client_address = ("::ffff:192.0.2.1", 1234)
        self.assertFalse(client._is_loopback())

    def test_invalid_events_http_and_store(self):
        self.serve()
        for options in ([1], ["yes", " "], "ab", [None]):
            with self.assertRaises(ValueError):
                self.app.store.create_decision("q", options)
            self.post({"question": "q", "options": options}, 400, "/api/decisions")
        for key in ("hub", "executor", "advisor"):
            for value in (True, float("nan"), float("inf"), float("-inf")):
                counts = dict(hub=0, executor=0, advisor=0)
                counts[key] = value
                with self.assertRaises(ValueError):
                    self.app.store.record_token_day("2026-12-30", **counts)
                self.post(counts, 400, "/api/tokens")
        self.request("/api/tokens", 400, "POST", '{"hub":1e999}', {"Content-Type": "application/json"})

    def test_mixed_inbox(self):
        inbox = self.app.inbox
        inbox.inbox_dir.mkdir(exist_ok=True)
        path = inbox.inbox_dir / "mixed.json"
        path.write_text("""[
            {"type":"task","title":"first"},
            {"type":"task","title":"bad","progress":3.5},
            {"type":"decision","options":[1]},
            {"type":"decision","options":"ab"},
            {"type":"tokens","hub":1e999},
            {"type":"tokens","advisor":true},
            {"type":"task","title":"last"}
        ]""")
        broken = inbox.inbox_dir / "broken.json"
        broken.write_text("{")
        self.assertEqual(inbox.poll(), 2)
        self.assertFalse(path.exists())
        self.assertFalse(broken.exists())
        self.assertTrue(list(inbox.processed_dir.glob("*mixed.json")))
        isolated, = inbox.processed_dir.glob("*broken.bad.json")
        self.assertEqual(isolated.read_text(), "{")
        self.assertEqual(inbox.poll(), 0)
        self.assertEqual([task["title"] for task in self.app.store.get_tasks()], ["last", "first"])

    def verify(self, commands, **kwargs):
        workspace = self.root / "workspace"
        (workspace / "scripts").mkdir(parents=True, exist_ok=True)
        (workspace / "tests").mkdir(exist_ok=True)
        (workspace / "scripts/verify_ok.py").touch()
        receipt = self.root / "receipt.json"
        receipt.write_text(json.dumps({"workspace": str(workspace), "task_id": "T-1",
                                       "snapshot_hash": snapshot_hash(workspace)[0], "commands": commands}))
        return verify_receipt(receipt, **kwargs)

    @patch("tribody.verify.subprocess.run")
    def test_rejected_commands_never_launch(self, run):
        commands = ["pytest " + arg for arg in (
            "-o foo", "-p bar", "-c baz", "-ofoo", "-pbar", "-cbaz", "--override-ini=x",
            "--confcutdir=x", "--rootdir=x", "--import-mode=x", "--basetemp=x", "--log-file=../evil",
            "/evil", "C:/evil")]
        commands += ["python -m unittest discover " + arg for arg in
                     ("-s ../evil", "-t../evil", "--start-directory=../evil", "-s=/evil", "--top-level-directory /evil")]
        commands += ["python -m unittest -s ../evil", "python scripts/verify/../../evil.py",
                     "python scripts/verify_ok.py ../evil"]
        commands += ["pytest " + arg for arg in (
            "-qpfoo", "-qofoo", "-qcfoo", "-z", "@args.txt", "--ini=x", "--addopts=x",
            "//server/share", r"\\server\share", "--log-file=C:/evil")]
        commands += ["python -m unittest discover " + arg for arg in (
            "-vs../outside", "-vt../outside", "-vs=../outside", "-vs=//server/share",
            "-vtC:/outside", r"-s \\server\share", "--top-level-directory=//server/share")]
        commands += ["pytest --pyargs unittest", "pytest --unknown", "pytest --verbose=yes",
                     "pytest --color bad", "pytest --maxfail -1"]
        commands += ["python -m unittest discover " + arg for arg in (
            "-s unittest", "unittest", "tests test*.py unittest", "-vsunittest",
            "-t unittest", "--start-directory=unittest", "--top-level-directory unittest",
            "-s scripts/verify_ok.py", "--durations -1", "--durations=3.5", "--durations")]
        commands.append(r"py -3 scripts\verify_ok.py")
        result = self.verify(commands)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertTrue(result["hash_matches_before"])
        self.assertEqual(len(result["results"]), len(commands))
        run.assert_not_called()

    @patch("tribody.verify.subprocess.run")
    def test_paths_resolve_inside_workspace(self, run):
        workspace = self.root / "workspace"
        workspace.mkdir()
        outside = self.root / "outside"
        outside.mkdir()
        try:
            (workspace / "link").symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            self.skipTest(str(exc))
        commands = ["pytest link", "pytest --log-file=link/log", "pytest link/test.py::test_ok",
                    "python -m unittest discover -vslink", "python -m unittest discover -vt=link",
                    "python -m unittest discover --start-directory link", "python -m unittest link"]
        result = self.verify(commands)
        self.assertTrue(result["hash_matches_before"])
        self.assertEqual(result["verdict"], "FAIL")
        run.assert_not_called()

    @patch("tribody.verify.subprocess.run")
    def test_safe_flag_clusters(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        result = self.verify(["pytest -qvxs tests", "python -m unittest discover -vstests -t ."])
        self.assertEqual(result["verdict"], "PASS")
        self.assertEqual(run.call_count, 2)

    @patch("tribody.verify.subprocess.run")
    def test_allowed_long_options_and_discovery_directories(self, run):
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        commands = [
            "pytest --verbose --quiet --exitfirst --maxfail 2 --durations=3 --tb short "
            "--no-header --color=auto --showlocals tests",
            "python -m unittest discover --durations 3",
            "python -m unittest discover --durations=3",
            "python -m unittest discover tests test*.py .",
            "python -m unittest discover -vs tests -t=.",
            "python -m unittest discover --start-directory=tests --top-level-directory .",
        ]
        result = self.verify(commands)
        self.assertEqual(result["verdict"], "PASS", result["results"])
        self.assertEqual(run.call_count, len(commands))

    @patch("tribody.verify.subprocess.run")
    def test_verifier_success_and_failures(self, run):
        cmd = "python scripts/verify_ok.py"
        run.return_value = subprocess.CompletedProcess([], 0, "", "")
        self.assertEqual(self.verify([cmd])["verdict"], "PASS")
        self.assertEqual(self.verify([cmd], allowed_prefixes=("python scripts/verify",))["verdict"], "PASS")
        run.side_effect = [subprocess.TimeoutExpired(cmd, 2), OSError("missing")]
        result = self.verify([cmd, cmd], timeout_seconds=2)
        self.assertEqual(result["verdict"], "FAIL")
        self.assertEqual([r["error"] for r in result["results"]],
                         ["command timed out after 2s", "command execution failed: missing"])

    def test_frontend(self):
        web = Path(__file__).resolve().parents[1] / "web"
        for name in ("orbit", "widget", "cockpit"):
            source = (web / (name + ".js")).read_text(encoding="utf-8")
            self.assertIn("safeColor(", source)
        self.assertIn("esc(task.rework_count)", source)
        self.assertIn("esc(task.progress ?? 0)", source)
