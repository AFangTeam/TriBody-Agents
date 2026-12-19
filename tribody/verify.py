"""Deterministic snapshot hashing and isolated receipt verification (macOS/Linux/Windows)."""

from __future__ import annotations

import hashlib
import json
import os
import ntpath
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Any

from .store import utc_now

EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "data", ".tribody", ".pytest_cache"}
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
            if any(part in EXCLUDED_DIRS or part.startswith(".") for part in rel.parts):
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
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt


_PYTEST_DISALLOWED_FLAGS = {
    "-c",
    "-o",
    "-p",
    "--override-ini",
    "--confcutdir",
    "--rootdir",
    "--import-mode",
    "--basetemp",
}


def _split_cmd(cmd: str) -> list[str]:
    argv = shlex.split(cmd, posix=(os.name != "nt"))
    if os.name == "nt":
        argv = [part[1:-1] if len(part) >= 2 and part[0] == part[-1] and part[0] in "\"'" else part for part in argv]
    return argv


def _has_unsafe_path_arg(arg: str) -> bool:
    if arg.startswith("-"):
        return False
    norm = arg.replace("\\", "/")
    parts = [p for p in norm.split("/") if p]
    if ".." in parts:
        return True
    if os.path.isabs(arg) or re.match(r"^[A-Za-z]:", arg):
        return True
    return False


def _is_python_invoker(raw_argv: list[str]) -> int:
    """Return index of the first argument after python/python3/py -3, or 0 if not a python invoker."""
    if not raw_argv:
        return 0
    name = ntpath.basename(raw_argv[0]).lower()
    if name in ("py", "py.exe") and raw_argv[1:2] == ["-3"]:
        return 2
    if re.fullmatch(r"python(?:[0-9]+(?:\.[0-9]+)*)?(?:\.exe)?", name):
        return 1
    return 0


def _is_allowed_command(cmd: str, workspace: Path, allowed_prefixes: tuple[str, ...]) -> bool:
    try:
        raw_argv = _split_cmd(cmd)
    except ValueError:
        return False
    if not raw_argv:
        return False

    if allowed_prefixes != DEFAULT_ALLOWED_PREFIXES:
        for prefix in allowed_prefixes:
            try:
                p_argv = _split_cmd(prefix)
            except ValueError:
                continue
            if p_argv and raw_argv[:len(p_argv)] == p_argv:
                return True
        return False

    # 1) python/python3/py -3 -m unittest ...
    py_idx = _is_python_invoker(raw_argv)
    if py_idx:
        rest = raw_argv[py_idx:]
        if len(rest) >= 2 and rest[0] == "-m" and rest[1] == "unittest":
            return all(not _has_unsafe_path_arg(arg) for arg in rest[2:])
        # 2) python/python3/py -3 scripts/verify*.py ...
        if rest:
            script_arg = rest[0]
            if not _has_unsafe_path_arg(script_arg):
                scripts_root = (workspace / "scripts").resolve()
                candidate = (workspace / script_arg).resolve()
                if (
                    candidate.is_relative_to(scripts_root)
                    and candidate.name.startswith("verify")
                    and candidate.suffix.lower() == ".py"
                    and all(not _has_unsafe_path_arg(arg) for arg in rest[1:])
                ):
                    return True
        return False

    # 3) exact pytest binary (blocks pytest_evil, config/plugin injection, and path traversal)
    if ntpath.basename(raw_argv[0]).lower() in ("pytest", "pytest.exe"):
        for arg in raw_argv[1:]:
            flag = arg.split("=", 1)[0]
            if flag in _PYTEST_DISALLOWED_FLAGS:
                return False
            if _has_unsafe_path_arg(arg):
                return False
        return True

    return False


def _build_argv(cmd: str) -> list[str]:
    argv = _split_cmd(cmd)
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
) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    workspace = Path(receipt["workspace"]).resolve()
    before_hash, _ = snapshot_hash(workspace)
    hash_matches_before = before_hash == receipt.get("snapshot_hash")

    results: list[dict[str, Any]] = []
    all_passed = hash_matches_before
    for cmd in receipt.get("commands", []):
        if not isinstance(cmd, str) or not _is_allowed_command(cmd, workspace, allowed_prefixes):
            results.append({"command": cmd, "ok": False, "error": "command not in verification allowlist"})
            all_passed = False
            continue
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        try:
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
        except subprocess.TimeoutExpired:
            all_passed = False
            results.append({"command": cmd, "ok": False, "error": f"command timed out after {timeout_seconds}s"})
            continue
        except OSError as exc:
            all_passed = False
            results.append({"command": cmd, "ok": False, "error": f"command execution failed: {exc}"})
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
    verdict = "PASS" if (all_passed and clean_tree) else "FAIL"
    return {
        "verdict": verdict,
        "task_id": receipt.get("task_id"),
        "hash_matches_before": hash_matches_before,
        "clean_tree_after": clean_tree,
        "expected_hash": receipt.get("snapshot_hash"),
        "observed_hash": before_hash,
        "results": results,
        "verified_at": utc_now(),
    }
