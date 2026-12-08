"""Deterministic snapshot hashing and isolated receipt verification."""

from __future__ import annotations

import hashlib
import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

from .store import utc_now

EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", "data", ".tribody", ".pytest_cache"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".log", ".tmp", ".env"}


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


def verify_receipt(
    receipt_path: Path,
    allowed_prefixes: tuple[str, ...] = ("python3 -m unittest", "pytest", "python3 scripts/verify"),
    timeout_seconds: int = 120,
) -> dict[str, Any]:
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    workspace = Path(receipt["workspace"]).resolve()
    before_hash, _ = snapshot_hash(workspace)
    hash_matches_before = before_hash == receipt.get("snapshot_hash")

    results: list[dict[str, Any]] = []
    all_passed = hash_matches_before
    for cmd in receipt.get("commands", []):
        if not any(cmd.strip().startswith(prefix) for prefix in allowed_prefixes):
            results.append({"command": cmd, "ok": False, "error": "command not in verification allowlist"})
            all_passed = False
            continue
        proc = subprocess.run(
            shlex.split(cmd),
            cwd=str(workspace),
            capture_output=True,
            text=True,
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
