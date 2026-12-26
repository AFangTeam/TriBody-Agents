import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tribody.store import TriBodyStore
from tribody.verify import create_receipt, verify_receipt


class VerificationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.ws = self.home / "source"
        self.ws.mkdir()
        (self.ws / "test_sample.py").write_text(
            "import unittest\nclass Example(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n"
        )
        self.receipt = self.home / "receipt.json"
        self.review = self.home / "review.json"
        self.create()

    def create(self, task="example", commands=None, **flags):
        if commands is None:
            commands = ["python -m unittest"]
        row = create_receipt(self.ws, task, commands, output_path=self.receipt, **flags)
        self.row = dict(task_id=task, snapshot_hash=row["snapshot_hash"], verdict="PASS")

    def check(self, **kwargs):
        return verify_receipt(self.receipt, data_dir=self.home, **kwargs)

    def submit(self, **changes):
        self.review.write_text(json.dumps({**self.row, **changes}))
        return self.check()["status"]

    def test_hidden_source_changes_invalidate_review(self):
        for name in (".agents/skills/tribody-setup/SKILL.md", ".github/workflows/test.yml"):
            with self.subTest(name=name):
                source = self.ws / name
                source.parent.mkdir(parents=True)
                source.write_text("original")
                self.create(release=True)
                self.assertEqual(self.submit(), "done")
                source.write_text("modified")
                stale = self.check()
                self.assertFalse(stale["hash_matches_before"])
                self.assertEqual(stale["status"], "review")
                self.create(release=True)
                self.assertEqual(self.check()["status"], "review")

    def test_cache_changes_leave_snapshot_intact(self):
        for name in (".git/HEAD", ".mypy_cache/item", ".ruff_cache/item", ".DS_Store",
                     ".pytest_cache/item", "data/state.json", "logs/output", ".venv/bin/tool"):
            path = self.ws / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("runtime")
        self.assertTrue(self.check()["hash_matches_before"])

    def test_review_requires_exact_identity_and_pass(self):
        for change in (dict(task_id="other"), dict(verdict="FAIL"),
                       dict(snapshot_hash="snapshot:" + self.row["snapshot_hash"])):
            self.review.write_text(json.dumps({**self.row, **change}))
            self.assertEqual(self.check(review_path=self.review)["verdict"], "FAIL")
        self.assertEqual(self.check()["verdict"], "PASS")

    def test_required_review_cannot_replace_checks(self):
        for flag in ("release", "high_risk", "require_review"):
            with self.subTest(flag=flag):
                self.create(commands=[], **{flag: True})
                self.assertEqual(self.submit(), "review")
                self.assertEqual(self.check()["machine_verdict"], "FAIL")
        self.create(commands=[])
        self.assertEqual(self.check(review_path=self.review)["machine_verdict"], "FAIL")

    def test_allowlist_and_post_check_hash(self):
        self.create(commands=["pytest-other"])
        self.assertIn("allowlist", self.check()["results"][0]["error"])
        with (self.ws / "test_sample.py").open("a") as source:
            source.write("from pathlib import Path\nPath('changed').touch()\n")
        self.create()
        result = self.check()
        self.assertTrue(result["results"][0]["ok"])
        self.assertFalse(result["clean_tree_after"])
        self.assertEqual(result["verdict"], "FAIL")

    def test_release_cli(self):
        def cli(*args, code=0):
            proc = subprocess.run(
                [sys.executable, "-m", "tribody", "--data-dir", str(self.home), "verify", *args],
                capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(proc.returncode, code, proc.stderr)
            return json.loads(proc.stdout)

        cli("create", "--release", "--workspace", str(self.ws), "--out",
            str(self.receipt), "--task-id", "example")
        blocked = cli("check", str(self.receipt), code=1)
        self.assertEqual(blocked["status"], "review")
        self.assertIn("command", blocked["machine_error"])
        receipt = cli("create", "--release", "--workspace", str(self.ws), "--out",
                      str(self.receipt), "--task-id", "example", "--command", "python -m unittest")
        self.assertEqual(cli("check", str(self.receipt), code=1)["machine_verdict"], "PASS")
        self.review.write_text(json.dumps(dict(self.row, snapshot_hash=receipt["snapshot_hash"])))
        self.assertEqual(cli("check", str(self.receipt), "--review", str(self.review))["status"], "done")
        self.assertEqual(cli("check", str(self.receipt))["verdict"], "PASS")

    def test_rotation_is_optional_and_bounded(self):
        store = TriBodyStore(self.home)
        args = ("example", "executor", "demo")
        self.assertNotIn("rotation_reason", store.upsert_session(*args))
        store.upsert_session(*args, rotation_reason="quota")
        self.assertEqual(store.upsert_session(*args)["rotation_reason"], "quota")
        with self.assertRaises(ValueError):
            store.upsert_session(*args, rotation_reason="private notes")
