import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tribody.store import TriBodyStore
from tribody.verify import create_receipt, load_sampling, verify_receipt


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
        self.ledger = self.home / "audit-sampling.json"
        self.create()

    def create(self, task="example", commands=None, **flags):
        if commands is None:
            commands = ["python -m unittest"]
        row = create_receipt(self.ws, task, commands, output_path=self.receipt, **flags)
        self.row = dict(task_id=task, diff_hash=row["snapshot_hash"], request_id="first", verdict="PASS")

    def check(self, **kwargs):
        return verify_receipt(self.receipt, data_dir=self.home, **kwargs)

    def submit(self, **changes):
        self.review.write_text(json.dumps({**self.row, **changes}))
        return self.check()["status"]

    def counters(self):
        return load_sampling(self.ledger)["counters"]

    def test_legacy_is_extended_only_on_write(self):
        old = dict(rate=.75, checks=19, failures=7, pass_streak=3,
                   selections={"legacy": True}, review_ids=["unbound"])
        self.ledger.write_text(json.dumps(old))
        self.assertEqual(load_sampling(self.ledger)["schema_version"], 2)
        self.assertEqual(json.loads(self.ledger.read_text()), old)
        self.assertEqual(self.submit(request_id="unbound"), "review")
        state = load_sampling(self.ledger)
        for key in old:
            self.assertEqual(state[key], old[key])
        self.assertEqual(state["counters"]["review_pass"], 0)
        self.assertEqual(state["counters"]["machine_first_pass"], 1)

    def test_legacy_reader_round_trip(self):
        legacy = dict(rate=.65, checks=13, failures=2, pass_streak=4, selections={"old": True})
        self.ledger.write_text(json.dumps(legacy))
        self.assertEqual(self.submit(), "done")
        upgraded = json.loads(self.ledger.read_text())
        self.assertEqual(upgraded["schema_version"], 2)
        # A legacy reader sees its original fields and preserves unknown keys.
        rollback = json.loads(self.ledger.read_text())
        self.assertEqual({k: rollback[k] for k in legacy}, legacy)
        rollback["checks"] += 1
        self.ledger.write_text(json.dumps(rollback))
        self.assertEqual(self.submit(), "done")
        self.assertEqual(json.loads(self.ledger.read_text()), dict(upgraded, checks=14))

    def test_hidden_source_changes_invalidate_review(self):
        for i, name in enumerate((".agents/skills/tribody-setup/SKILL.md", ".github/workflows/test.yml")):
            with self.subTest(name=name):
                source = self.ws / name
                source.parent.mkdir(parents=True)
                source.write_text("original")
                self.create(release=True)
                self.assertEqual(self.submit(request_id=f"review-{i}"), "done")
                source.write_text("modified")
                stale = self.check()
                self.assertFalse(stale["hash_matches_before"])
                self.assertEqual(stale["status"], "review")
                self.create(release=True)
                self.assertEqual(self.check()["status"], "review")
                self.assertEqual(self.counters()["review_pass"], i + 1)

    def test_cache_changes_leave_snapshot_intact(self):
        for name in (".git/HEAD", ".mypy_cache/item", ".ruff_cache/item", ".DS_Store",
                     ".pytest_cache/item", "data/state.json", "logs/output", ".venv/bin/tool"):
            path = self.ws / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("runtime")
        self.assertTrue(self.check()["hash_matches_before"])

    def test_required_review_cannot_replace_checks(self):
        for flag in ("release", "high_risk", "l1"):
            with self.subTest(flag=flag):
                self.create(flag, commands=[], **{flag: True})
                self.review.write_text(json.dumps(self.row))
                result = self.check()
                self.assertEqual(result["status"], "review")
                self.assertEqual(result["machine_verdict"], "FAIL")
                self.assertIn("command", result["machine_error"])
        self.assertEqual(self.counters()["machine_first_fail"], 3)
        self.assertEqual(self.counters()["review_pass"], 0)
        self.assertEqual(self.counters()["closed_done"], 0)

    def test_empty_commands_on_dynamic_review(self):
        self.create(commands=[])
        self.assertEqual(self.check()["status"], "done")
        with patch("tribody.verify.random.random", return_value=0):
            self.assertEqual(self.check(sample=True)["machine_verdict"], "FAIL")
        self.assertEqual(self.submit(), "review")
        self.assertEqual(self.counters()["review_pass"], 0)

    def test_failed_retry_and_machine_only_closure(self):
        self.create(commands=["disallowed"])
        for _ in range(3):
            self.assertEqual(self.submit(), "review")
        self.assertEqual(self.counters()["review_pass"], 0)
        self.assertEqual(self.counters()["machine_first_fail"], 1)
        self.assertEqual(self.counters()["machine_retry_fail"], 1)
        self.create("ordinary")
        self.review.unlink()
        for _ in range(2):
            self.assertEqual(self.check()["verdict"], "PASS")
        self.assertEqual(self.counters()["machine_first_pass"], 1)
        self.assertEqual(self.counters()["closed_done"], 1)

    def test_replay_and_changed_verdict(self):
        self.create(release=True)
        for _ in range(2):
            self.assertEqual(self.submit(), "done")
        self.assertEqual(self.submit(verdict="FAIL"), "review")
        self.assertEqual(self.counters()["review_fail"], 0)
        self.assertEqual(self.submit(request_id="second", verdict="FAIL"), "review")
        self.assertEqual(self.counters()["review_fail"], 1)
        self.assertEqual(self.submit(), "review")
        (self.ws / "changed").write_text("new")
        self.create(release=True)
        self.assertEqual(self.check()["status"], "review")
        self.assertEqual(self.submit(), "review")
        self.create("other", high_risk=True)
        self.assertEqual(self.submit(), "review")
        self.assertEqual(self.counters()["review_pass"], 1)
        self.assertEqual(self.counters()["closed_done"], 1)
        self.assertEqual(self.submit(request_id="fresh"), "done")

    def test_missing_and_conflicting_identity(self):
        for flag in ("high_risk", "release", "l1"):
            self.create(flag, **{flag: True})
            self.assertEqual(self.check()["status"], "review")
            self.assertFalse(self.review.exists())
        for field in ("task_id", "diff_hash", "request_id", "verdict"):
            for value in (None, "", " "):
                self.assertEqual(self.submit(**{field: value}), "review")
        self.assertEqual(self.submit(base_commit="other"), "review")
        self.assertEqual(self.submit(snapshot="other"), "review")
        self.assertEqual(self.counters()["review_pass"], 0)
        digest = self.row.pop("diff_hash")
        self.assertEqual(self.submit(snapshot="snapshot:" + digest, base_commit=digest), "done")
        self.assertEqual(self.check(task_id="different")["status"], "review")

    def test_sampling_sticks_and_corrupt_ledger_fails_closed(self):
        with patch("tribody.verify.random.random", return_value=.01) as draw:
            self.assertEqual(self.check(sample=True)["status"], "review")
            self.assertEqual(self.check()["status"], "review")
            self.assertEqual(self.check(sample=True)["status"], "review")
            draw.assert_called_once()
        self.assertEqual(self.submit(), "done")
        self.assertNotIn(str(self.home), self.ledger.read_text())
        self.ledger.write_text("{")
        self.assertEqual(self.check()["status"], "review")
        self.assertEqual(self.ledger.read_text(), "{")

    def test_task_directory_fallback_and_mismatch(self):
        directory = self.home / "tasks" / "example"
        directory.mkdir(parents=True)
        self.receipt = directory / "receipt.json"
        self.review = directory / "review.json"
        self.create(high_risk=True)
        receipt = json.loads(self.receipt.read_text())
        del receipt["task_id"]
        self.receipt.write_text(json.dumps(receipt))
        self.assertEqual(self.submit(), "done")
        self.create("other", release=True)
        self.assertEqual(self.submit(request_id="other"), "review")
        self.assertEqual(self.counters()["review_pass"], 1)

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
        self.review.write_text(json.dumps(dict(self.row, diff_hash=receipt["snapshot_hash"])))
        self.assertEqual(cli("check", str(self.receipt), "--review", str(self.review))["status"], "done")
        self.assertEqual(cli("check", str(self.receipt))["verdict"], "PASS")
        self.assertEqual(self.counters()["review_pass"], 1)

    def test_rotation_is_optional_and_bounded(self):
        store = TriBodyStore(self.home)
        args = ("example", "executor", "demo")
        self.assertNotIn("rotation_reason", store.upsert_session(*args))
        store.upsert_session(*args, rotation_reason="quota")
        self.assertEqual(store.upsert_session(*args)["rotation_reason"], "quota")
        with self.assertRaises(ValueError):
            store.upsert_session(*args, rotation_reason="private notes")

    def test_conflicting_goal_requires_escalation(self):
        templates = Path(__file__).resolve().parents[1] / "templates"
        for name in ("TASK_BRIEF.md", "AGENTS_SNIPPET.template.md"):
            brief = (templates / name).read_text(encoding="utf-8")
            for phrase in ("Protected Invariants", "Counterexample", "omit a required field",
                           "stop and report the conflict", "Never silently weaken",
                           "independent read-only", "--high-risk", "--release"):
                self.assertIn(phrase, brief)
