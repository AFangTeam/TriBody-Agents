"""Deterministic snapshot hashing and isolated receipt verification (macOS/Linux/Windows)."""

from __future__ import annotations

import hashlib
import json
import ntpath
import os
import random
import re
import shlex
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .config import _atomic_write_json, resolve_data_dir
from .store import utc_now

EXCLUDED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "node_modules",
    ".tribody", ".pytest_cache", ".mypy_cache", ".ruff_cache",
}
EXCLUDED_FILES = {".git", ".DS_Store", ".env"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp", ".env"}

DEFAULT_ALLOWED_PREFIXES: tuple[str, ...] = (
    "python -m unittest",
    "python3 -m unittest",
    "py -3 -m unittest",
    "py -3 scripts/verify",
    "pytest",
    "python scripts/verify",
    "python3 scripts/verify",
)


def snapshot_hash(root: Path, include_globs: list[str] | None = None) -> tuple[str, int]:
    """Compute a deterministic SHA-256 hash over tracked/source files inside root."""
    root = root.resolve()
    files: list[Path] = []
    if include_globs:
        seen: set[Path] = set()
        for pattern in include_globs:
            for p in sorted(root.glob(pattern)):
                if p.is_file() and p not in seen:
                    seen.add(p)
                    files.append(p)
    else:
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(root)
            if rel.parts[0] in {"data", "logs"} or any(part in EXCLUDED_DIRS for part in rel.parts[:-1]):
                continue
            if p.name in EXCLUDED_FILES:
                continue
            if p.suffix.lower() in EXCLUDED_SUFFIXES:
                continue
            files.append(p)

    h = hashlib.sha256()
    for p in sorted(files):
        rel_str = p.relative_to(root).as_posix()
        h.update(rel_str.encode("utf-8"))
        h.update(b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
        h.update(b"\n")
    return f"sha256:{h.hexdigest()}", len(files)


def create_receipt(
    workspace: Path,
    task_id: str,
    commands: list[str],
    artifacts: list[str] | None = None,
    summary: str = "",
    output_path: Path | None = None,
    *,
    high_risk: bool = False,
    release: bool = False,
    l1: bool = False,
    sample: bool = False,
) -> dict[str, Any]:
    digest, file_count = snapshot_hash(workspace)
    receipt = {
        "schema_version": 1,
        "task_id": task_id,
        "workspace": str(workspace.resolve()),
        "snapshot_hash": digest,
        "file_count": file_count,
        "commands": commands,
        "artifacts": artifacts or [],
        "summary": summary,
        "created_at": utc_now(),
    }
    for key, enabled in (("high_risk", high_risk), ("release", release), ("l1", l1), ("sample", sample)):
        if enabled:
            receipt[key] = True
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


def _build_argv(cmd: str) -> list[str]:
    argv = shlex.split(cmd, posix=(os.name != "nt"))
    if os.name == "nt":
        argv = [part[1:-1] if len(part) >= 2 and part[0] == part[-1] and part[0] in "\"'" else part for part in argv]
    if argv:
        name = ntpath.basename(argv[0]).lower()
        if name in ("py", "py.exe") and argv[1:2] == ["-3"]:
            argv[:2] = [sys.executable]
        elif re.fullmatch(r"python(?:[0-9]+(?:\.[0-9]+)*)?(?:\.exe)?", name):
            argv[0] = sys.executable
    return argv


def verify_receipt(
    receipt_path: Path,
    allowed_prefixes: tuple[str, ...] = DEFAULT_ALLOWED_PREFIXES,
    timeout_seconds: int = 120,
    *,
    data_dir: Path | None = None,
    review_path: Path | None = None,
    task_id: str | None = None,
    high_risk: bool = False,
    release: bool = False,
    l1: bool = False,
    sample: bool = False,
) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    workspace = Path(receipt["workspace"]).resolve()
    before_hash, _ = snapshot_hash(workspace)
    hash_matches_before = before_hash == receipt.get("snapshot_hash")

    results: list[dict[str, Any]] = []
    all_passed = hash_matches_before
    commands = receipt.get("commands", [])
    if not isinstance(commands, list) or not all(isinstance(cmd, str) and cmd.strip() for cmd in commands):
        results.append({"ok": False, "error": "commands must be a list of nonempty strings"})
        all_passed = False
        commands = []
    for cmd in commands:
        if not any(cmd.strip().startswith(prefix) for prefix in allowed_prefixes):
            results.append({"command": cmd, "ok": False, "error": "command not in verification allowlist"})
            all_passed = False
            continue
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        proc = subprocess.run(
            _build_argv(cmd),
            cwd=str(workspace),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_seconds,
        )
        ok = proc.returncode == 0
        all_passed = all_passed and ok
        results.append({
            "command": cmd,
            "ok": ok,
            "returncode": proc.returncode,
            "stdout_tail": proc.stdout[-400:],
            "stderr_tail": proc.stderr[-400:],
        })

    after_hash, _ = snapshot_hash(workspace)
    clean_tree = after_hash == before_hash
    directory = receipt_path.resolve().parent
    task = task_id if task_id is not None else receipt.get("task_id", directory.name)
    home = resolve_data_dir(data_dir)
    required = high_risk or release or l1 or any(receipt.get(k) for k in (
        "high_risk", "release", "l1", "review_required"))
    passed = all_passed and clean_tree
    if not isinstance(task, str) or not task.strip() or receipt.get("task_id", task) != task:
        passed = False
    if directory.parent == home / "tasks" and task != directory.name:
        passed = False
    if not _matches(receipt, before_hash):
        passed = False
    result = {
        "verdict": "FAIL",
        "machine_verdict": "PASS" if passed else "FAIL",
        "status": "review",
        "task_id": task,
        "hash_matches_before": hash_matches_before,
        "clean_tree_after": clean_tree,
        "expected_hash": receipt.get("snapshot_hash"),
        "observed_hash": before_hash,
        "results": results,
        "verified_at": utc_now(),
    }
    ledger = home / "audit-sampling.json"
    try:
        with _ledger_lock(ledger):
            state = load_sampling(ledger)
            # Attribute stale receipt failures to the expected snapshot.
            digest = receipt.get("snapshot_hash") or before_hash
            key = hashlib.sha256(json.dumps([task, digest]).encode()).hexdigest()
            seen = state["seen_snapshots"].setdefault(key, {})
            selections = state["selections"]
            if (sample or receipt.get("sample")) and key not in selections:
                selections[key] = random.random() < state["rate"]
            path = review_path or receipt_path.with_name("review.json")
            if required or selections.get(key) or review_path is not None or path.exists():
                seen["required"] = True
            result["review_required"] = bool(seen.get("required"))
            if result["review_required"] and not commands:
                passed = False
                result["machine_verdict"] = "FAIL"
                result["machine_error"] = "Required review needs at least one verification command"

            counts = state["counters"]
            if "first" not in seen:
                seen["first"] = passed
                counts["machine_first_pass" if passed else "machine_first_fail"] += 1
            elif not passed and not seen.get("retry_failed"):
                seen["retry_failed"] = True
                counts["machine_retry_fail"] += 1

            if passed and result["review_required"]:
                try:
                    row = json.loads(path.read_text(encoding="utf-8"))
                    passed = _record_review(state, seen, row, task, before_hash)
                except (OSError, ValueError) as exc:
                    passed = False
                    result["review_error"] = "Missing or unreadable review" if isinstance(exc, OSError) else str(exc)
            if passed and not seen.get("closed_done"):
                seen["closed_done"] = True
                counts["closed_done"] += 1
            _atomic_write_json(ledger, state)
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        result["review_error"] = "Cannot safely read or persist audit ledger"
        return result
    if passed:
        result.update(verdict="PASS", status="done")
    return result


COUNTERS = ("machine_first_pass", "machine_first_fail", "machine_retry_fail",
            "review_pass", "review_fail", "closed_done")


def load_sampling(path: Path) -> dict[str, Any]:
    """Extend a legacy ledger in memory only. Never infer events from totals."""
    state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if state.get("schema_version", 1) not in (1, 2):
        raise ValueError("Unknown ledger schema")
    state["schema_version"] = 2
    state.setdefault("rate", 0.20)
    state.setdefault("pass_streak", 0)
    state.setdefault("selections", {})
    state.setdefault("seen_snapshots", {})
    for name in COUNTERS:
        state.setdefault("counters", {}).setdefault(name, 0)
    return state


@contextmanager
def _ledger_lock(path: Path):
    """Serialize read/check/bind/replace across concurrent CLI processes."""
    with path.with_suffix(".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield  # Closing the handle releases the lock.


def _matches(row: dict, digest: str) -> bool:
    fields = ("diff_hash", "snapshot", "base_commit", "snapshot_hash")
    values = [row[k] for k in fields if k in row]
    return bool(values) and all(
        isinstance(value, str) and value.removeprefix("snapshot:") == digest
        for value in values
    )


def _record_review(state: dict, seen: dict, row: dict, task: str, digest: str) -> bool:
    if not isinstance(row, dict) or row.get("verdict") not in ("PASS", "FAIL"):
        raise ValueError("Expected a PASS or FAIL review")
    rid = row.get("request_id")
    if not isinstance(rid, str) or not rid.strip() or rid.strip() != rid:
        raise ValueError("Review requires a nonempty request_id")
    if not isinstance(task, str) or not task.strip() or row.get("task_id") != task:
        raise ValueError("Review task mismatch")
    if not any(k in row for k in ("diff_hash", "snapshot", "base_commit")) or not _matches(row, digest):
        raise ValueError("Review snapshot mismatch")

    bindings = state.setdefault("review_bindings", {})
    ids = state.setdefault("review_ids", [])
    verdict = row["verdict"]
    scope = {"task_id": task, "snapshot": digest, "verdict": verdict}
    if rid in bindings:
        if bindings[rid] != scope or seen.get("latest", rid) != rid:
            raise ValueError("Conflicting or superseded review request_id")
    elif rid in ids:
        raise ValueError("Historical request_id lacks a binding. Request a new review")
    else:
        bindings[rid] = scope
        ids.append(rid)
    seen["latest"] = rid
    bucket = "review_pass" if verdict == "PASS" else "review_fail"
    if not seen.get(bucket):
        state["counters"][bucket] += 1
        seen[bucket] = True
    return verdict == "PASS"
