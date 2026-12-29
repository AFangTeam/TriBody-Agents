"""Deterministic snapshot hashing and isolated receipt verification (macOS/Linux/Windows)."""

from __future__ import annotations

import argparse
import hashlib
import json
import ntpath
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import repo_root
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
    require_review: bool = False,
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
    for key, enabled in (("high_risk", high_risk), ("release", release), ("require_review", require_review)):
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


def _has_unsafe_path(arg: str) -> bool:
    return (arg.startswith(("/", "\\")) or bool(re.match(r"^[A-Za-z]:", arg))
            or ".." in re.split(r"[/\\]", arg))


def _workspace_path(value: str, workspace: Path) -> bool:
    if _has_unsafe_path(value):
        return False
    try:
        return (workspace / value).resolve().is_relative_to(workspace.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def _pytest_args(args: list[str], workspace: Path) -> bool:
    switches = {"--verbose", "--quiet", "--exitfirst", "--no-header", "--showlocals"}
    values = {
        "--maxfail": r"[0-9]+",
        "--durations": r"[0-9]+",
        "--tb": r"auto|long|short|line|native|no",
        "--color": r"yes|no|auto",
    }
    remaining = iter(args)
    for arg in remaining:
        if arg.startswith("@"):
            return False
        if arg in switches:
            continue
        if arg.startswith("--"):
            flag, sep, value = arg.partition("=")
            if flag not in values:
                return False
            if not re.fullmatch(values[flag], value if sep else next(remaining, "")):
                return False
        elif arg.startswith("-"):
            if not re.fullmatch(r"-[qvxs]+", arg):
                return False
        elif not _workspace_path(arg.partition("::")[0], workspace):
            return False
    return True


class _VerificationParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # A rejected receipt must not exit the verifier or print usage.
        raise ValueError(message)


def _unittest_args(args: list[str], workspace: Path) -> bool:
    def checked_path(value: str) -> str:
        if not _workspace_path(value, workspace):
            raise ValueError("invalid workspace path")
        return value

    def directory(value: str) -> str:
        # unittest imports a module when its discovery start is not a directory.
        if not value or not (workspace / checked_path(value)).is_dir():
            raise ValueError("expected an existing workspace directory")
        return value

    def duration(value: str) -> str:
        if not re.fullmatch(r"[0-9]+", value):
            raise ValueError("invalid duration count")
        return value

    parser = _VerificationParser(add_help=False, allow_abbrev=False)
    for short, name in (("v", "verbose"), ("q", "quiet"), ("f", "failfast"),
                        ("c", "catch"), ("b", "buffer"), ("h", "help")):
        parser.add_argument("-" + short, "--" + name, action="store_true")
    parser.add_argument("--locals", action="store_true")
    parser.add_argument("--durations", type=duration)
    parser.add_argument("-k", type=checked_path)
    if args and args[0].lower() == "discover":
        args = args[1:]
        # Mirror unittest's positional order and argparse short-option clusters.
        for short, name, validate in (("s", "start-directory", directory),
                                      ("p", "pattern", checked_path),
                                      ("t", "top-level-directory", directory)):
            parser.add_argument("-" + short, "--" + name, type=validate)
            parser.add_argument(short, nargs="?", type=validate)
    else:
        parser.add_argument("tests", nargs="*", type=checked_path)
    try:
        parser.parse_args(args)
    except (ValueError, OSError, argparse.ArgumentError):
        return False
    return True


def _validate_command_args(argv: list[str], workspace: Path, cmd: str,
                           allowed_prefixes: tuple[str, ...]) -> bool:
    if allowed_prefixes != DEFAULT_ALLOWED_PREFIXES:
        return True
    # POSIX shlex can consume the leading backslashes of a Windows UNC path.
    if "\\\\" in cmd or any("\x00" in arg for arg in argv):
        return False
    rest = argv[1:]
    if any("=" in arg and not _workspace_path(arg.partition("=")[2], workspace) for arg in rest):
        return False
    if ntpath.basename(argv[0]).lower() in ("pytest", "pytest.exe"):
        return _pytest_args(rest, workspace)
    if rest[:2] == ["-m", "unittest"]:
        return _unittest_args(rest[2:], workspace)
    if not rest or _has_unsafe_path(rest[0]):
        return False
    try:
        scripts_root = (workspace / "scripts").resolve()
        candidate = (workspace / rest[0]).resolve()
        if not (scripts_root.is_relative_to(workspace.resolve())
                and candidate.is_relative_to(scripts_root)
                and candidate.name.startswith("verify") and candidate.suffix.lower() == ".py"):
            return False
    except (OSError, RuntimeError, ValueError):
        return False
    rest = rest[1:]
    return all(_workspace_path(arg, workspace) for arg in rest)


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
    require_review: bool = False,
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
    for cmd in commands if hash_matches_before else []:
        try:
            argv = _build_argv(cmd)
        except ValueError:
            argv = []
        if not argv or not any(
            cmd.strip() == prefix or cmd.strip().startswith(prefix + " ")
            or (prefix.endswith(" scripts/verify") and
                re.fullmatch(re.escape(prefix) + r"[\w-]*\.py(?: .*)?", cmd.strip()))
            for prefix in allowed_prefixes
        ) or not _validate_command_args(argv, workspace, cmd, allowed_prefixes):
            results.append({"command": cmd, "ok": False, "error": "command not in verification allowlist"})
            all_passed = False
            continue
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        try:
            proc = subprocess.run(
                argv,
                cwd=str(workspace),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
            )
        except (subprocess.TimeoutExpired, OSError) as exc:
            error = (f"command timed out after {timeout_seconds}s" if isinstance(exc, subprocess.TimeoutExpired)
                     else f"command execution failed: {exc}")
            results.append({"command": cmd, "ok": False, "error": error})
            all_passed = False
            continue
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
    task = task_id if task_id is not None else receipt.get("task_id")
    required = review_path is not None or high_risk or release or require_review or any(
        receipt.get(key) for key in ("high_risk", "release", "require_review", "review_required")
    )
    passed = all_passed and clean_tree
    if not isinstance(task, str) or not task.strip() or receipt.get("task_id") != task:
        passed = False
    home = data_dir or Path(os.environ.get("TRIBODY_HOME") or repo_root() / "data")
    if directory.parent == home.expanduser().resolve() / "tasks" and task != directory.name:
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
    result["review_required"] = required
    if required and not commands:
        result["machine_verdict"] = "FAIL"
        result["machine_error"] = "Required review needs at least one verification command"
        return result
    if passed and required:
        path = review_path or receipt_path.with_name("review.json")
        try:
            review = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            result["review_error"] = "Missing or unreadable review"
            return result
        if not (isinstance(review, dict) and review.get("verdict") == "PASS"
                and review.get("task_id") == task and review.get("snapshot_hash") == before_hash):
            result["review_error"] = "Expected PASS for this task and current snapshot"
            return result
    if passed:
        result.update(verdict="PASS", status="done")
    return result
