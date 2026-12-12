"""Read subscription windows via installed CLIs. Never return raw CLI responses."""

from __future__ import annotations

import datetime as dt
import json
import os
import queue
import signal
import subprocess
import threading
from pathlib import Path
from typing import Any


class QuotaError(RuntimeError):
    """Only a short, localizable status code may leave the reader."""


def _object(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _number(value: Any, maximum: int) -> float:
    if type(value) not in (int, float) or not 0 <= value <= maximum:
        raise QuotaError("invalid")
    return float(value)


def _reset(value: Any) -> str | None:
    if value is None or value == "":
        return None
    try:
        if type(value) in (int, float):
            when = dt.datetime.fromtimestamp(value, dt.timezone.utc)
        elif isinstance(value, str):
            when = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if when.tzinfo is None:
                raise QuotaError("invalid")
        else:
            raise QuotaError("invalid")
        return when.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError, OSError):
        raise QuotaError("invalid") from None


def _window(remaining: float, minutes: Any, reset: Any) -> dict:
    if minutes is not None and (type(minutes) is not int or minutes <= 0):
        raise QuotaError("invalid")
    if minutes is None:
        label = "unknown"
    elif minutes % 1440 == 0:
        label = f"{minutes // 1440}d"
    elif minutes % 60 == 0:
        label = f"{minutes // 60}h"
    else:
        label = f"{minutes}m"
    return {"remaining_pct": round(remaining, 2), "window_minutes": minutes,
            "window_label": label, "resets_at": _reset(reset)}


def _record(windows: list[dict]) -> dict:
    if not windows:
        raise QuotaError("invalid")
    limiting = min(windows, key=lambda w: w["remaining_pct"])
    return {"remaining_pct": limiting["remaining_pct"], "window_label": limiting["window_label"],
            "resets_at": limiting["resets_at"], "windows": windows}


def _failure(detail: Any) -> QuotaError:
    text = str(detail).lower()
    if any(s in text for s in ("unauthenticated", "unauthorized", "not logged in", "login",
                               "log in", "sign in", "not signed in", "not authenticated", "authentication required")):
        return QuotaError("login")
    return QuotaError("unavailable")


def _parse_agy(payload: dict) -> dict:
    if payload.get("status") != "SUCCESS":
        if "status" not in payload:
            raise QuotaError("invalid")
        raise _failure(payload)
    groups = _object(_object(payload.get("command")).get("data")).get("groups")
    if not isinstance(groups, list):
        raise QuotaError("invalid")
    pools: dict[str, list[dict]] = {}
    invalid = set()
    for group in groups:
        buckets = _object(group).get("buckets")
        if not isinstance(buckets, list):
            continue
        name = str(group.get("name", "")).lower()
        ids = [str(_object(b).get("id", "")).lower() for b in buckets]
        if "gemini" in name or any(key.startswith("gemini-") for key in ids):
            pool = "agy_gemini"
        elif "claude" in name or any(key.startswith("3p-") for key in ids):
            pool = "agy_shared"
        else:
            continue
        # A missing or malformed window may be the tightest. Never report the
        # less restrictive sibling by itself. Other, independent pools are OK.
        try:
            for bucket, key in zip(buckets, ids):
                fraction = _number(_object(bucket).get("remaining_fraction"), 1)
                tag = str(bucket.get("window", "")).lower()
                minutes = None
                if tag in ("weekly", "7d") or "weekly" in key:
                    minutes = 10080
                elif tag == "5h" or "5h" in key:
                    minutes = 300
                pools.setdefault(pool, []).append(_window(fraction * 100, minutes, bucket.get("reset_time")))
        except QuotaError:
            invalid.add(pool)
    records = {k: _record(v) for k, v in pools.items() if k not in invalid}
    if not records:
        raise QuotaError("invalid")
    return records


def _parse_codex(result: dict) -> dict:
    by_id = _object(result.get("rateLimitsByLimitId"))
    limits = _object(by_id.get("codex", result.get("rateLimits")))
    if "codex" not in by_id and limits.get("limitId") not in (None, "codex"):
        raise QuotaError("invalid")
    windows = []
    for slot in ("primary", "secondary"):
        if limits.get(slot) is None:
            continue
        row = _object(limits[slot])
        used = _number(row.get("usedPercent", row.get("used_percent")), 100)
        minutes = row.get("windowDurationMins", row.get("window_minutes"))
        windows.append(_window(100 - used, minutes, row.get("resetsAt", row.get("resets_at"))))
    return _record(windows)


def parse_claude_statusline(payload: dict) -> dict:
    """Read Claude Code subscription limits only. Never infer them from token usage."""
    limits = _object(_object(payload).get("rate_limits"))
    windows = []
    for slot, minutes in (("five_hour", 300), ("seven_day", 10080)):
        if limits.get(slot) is None:
            continue
        row = _object(limits[slot])
        used = _number(row.get("used_percentage"), 100)
        windows.append(_window(100 - used, minutes, row.get("resets_at")))
    return _record(windows)


def _command(name: str, env: dict[str, str]) -> list[str] | str:
    # Never pick up a program in the working directory via Windows' implicit search path.
    args = ["usage", "--json"] if name == "agy" else ["app-server"]
    extensions = (".exe", ".cmd", ".bat") if os.name == "nt" else ("",)
    for directory in env.get("PATH", "").split(os.pathsep):
        folder = Path(directory.strip('"'))
        if not folder.is_absolute():
            continue
        for extension in extensions:
            path = folder / (name + extension)
            if not path.is_file() or not os.access(path, os.X_OK):
                continue
            if extension in (".cmd", ".bat"):
                # cmd.exe needs an outer quote pair if a launcher path contains spaces.
                env["TRIBODY_QUOTA_CLI"] = str(path)
                cmd = Path(os.environ["SystemRoot"]) / "System32" / "cmd.exe"
                return f'"{cmd}" /d /v:off /s /c ""%TRIBODY_QUOTA_CLI%" {" ".join(args)}"'
            return [str(path), *args]
    raise QuotaError("missing")


def _agy_request(proc: subprocess.Popen) -> dict:
    output = proc.stdout.read(1024 * 1024).lstrip("\ufeff")
    if proc.wait() != 0:
        raise _failure(output)
    try:
        payload = json.loads(output)
    except ValueError:
        # Some versions print a startup notice before their JSON line.
        payload = json.loads(next((s for s in reversed(output.splitlines()) if s.lstrip().startswith("{")), ""))
    return _parse_agy(_object(payload))


def _codex_request(proc: subprocess.Popen) -> dict:
    def send(message: dict) -> None:
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    def response(request_id: int) -> dict:
        for line in proc.stdout:
            try:
                reply = _object(json.loads(line.lstrip("\ufeff")))
            except ValueError:
                continue
            if reply.get("id") == request_id:
                if reply.get("error"):
                    raise _failure(reply["error"])
                if not isinstance(reply.get("result"), dict):
                    raise QuotaError("invalid")
                return reply["result"]
        raise QuotaError("unavailable")

    send({"id": 1, "method": "initialize", "params": {
        "clientInfo": {"name": "tribody_quota", "version": "1.0"},
        "capabilities": {"experimentalApi": True}}})
    response(1)
    send({"method": "initialized"})
    send({"id": 2, "method": "account/rateLimits/read", "params": None})
    return _parse_codex(response(2))


def _stop(proc: subprocess.Popen) -> None:
    # npm shims can leave the actual CLI behind if only the launcher is stopped.
    try:
        if os.name == "nt":
            if proc.poll() is not None:
                return
            taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
            subprocess.run([str(taskkill), "/PID", str(proc.pid), "/T", "/F"], timeout=2,
                           capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            # A wrapper may already have exited while a child still holds the pipe.
            os.killpg(proc.pid, signal.SIGKILL)
    except (OSError, subprocess.TimeoutExpired):
        pass
    if proc.poll() is None:
        proc.kill()
    proc.wait(timeout=2)


def _fetch(name: str, timeout: float) -> dict:
    env = dict(os.environ)
    for key in ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY", "CODEX_API_KEY",
                "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_SOURCE_METADATA",
                "ANTIGRAVITY_TRAJECTORY_ID", "CODEX_THREAD_ID", "CODEX_TURN_ID"):
        env.pop(key, None)
    results = queue.SimpleQueue()

    def exchange() -> None:
        try:
            result = _agy_request(proc) if name == "agy" else _codex_request(proc)
        except QuotaError as exc:
            result = QuotaError(str(exc))
        except (ValueError, RecursionError):
            result = QuotaError("invalid")
        except OSError:
            result = QuotaError("unavailable")
        finally:
            for pipe in (proc.stdin, proc.stdout):
                if pipe:
                    try:
                        pipe.close()
                    except OSError:
                        pass
        results.put(result)

    try:
        proc = subprocess.Popen(
            _command(name, env), env=env, text=True, encoding="utf-8", errors="replace",
            stdin=subprocess.PIPE if name == "codex" else subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=os.name != "nt",
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        # One deadline covers startup and the full RPC handshake, including on Windows pipes.
        worker = threading.Thread(target=exchange, daemon=True)
        worker.start()
        try:
            result = results.get(timeout=timeout)
            if isinstance(result, QuotaError):
                raise result
            return result
        except queue.Empty:
            _stop(proc)
            raise QuotaError("timeout") from None
        finally:
            try:
                proc.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                _stop(proc)
            worker.join(timeout=1)
    except (OSError, subprocess.TimeoutExpired):
        raise QuotaError("unavailable") from None


def fetch_agy(timeout: float = 12) -> dict:
    return _fetch("agy", timeout)


def fetch_codex(timeout: float = 12) -> dict:
    return _fetch("codex", timeout)
