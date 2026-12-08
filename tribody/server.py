"""Zero-dependency HTTP server for the TriBody Cockpit and 3D Orbital Visualizer."""

from __future__ import annotations

import json
import mimetypes
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .config import load_config, repo_root, resolve_data_dir, save_config
from .demo import build_demo_snapshot, build_demo_tokens
from .orbit import project_orbit
from .routing import evaluate_routing, reserve_advisor_gate
from .store import TriBodyStore, utc_now


class TriBodyApp:
    """Shared application state for the HTTP server."""

    def __init__(self, data_dir: Path, demo_mode: bool = False) -> None:
        self.data_dir = data_dir
        self.store = TriBodyStore(data_dir)
        self.web_dir = repo_root() / "web"
        self.demo_mode = demo_mode

    def snapshot(self, force_demo: bool | None = None) -> dict[str, Any]:
        use_demo = self.demo_mode if force_demo is None else force_demo
        config = self.store.get_config()
        if use_demo:
            snap = build_demo_snapshot(config)
        else:
            quotas = self.store.get_quotas()
            gates = self.store.get_gates(limit=100)
            routing = evaluate_routing(quotas, gates, config)
            snap = {
                "is_demo": False,
                "server_time": utc_now(),
                "config": config,
                "quotas": quotas,
                "routing": routing,
                "tasks": self.store.get_tasks(),
                "decisions": self.store.get_decisions(),
                "sessions": self.store.get_sessions(),
                "dispatches": self.store.get_dispatches(limit=24),
                "gates": list(reversed(gates[-20:])),
            }
        snap["orbit"] = project_orbit(snap)
        return snap

    def tokens(self, days: int = 7, force_demo: bool | None = None) -> dict[str, Any]:
        days = max(1, min(90, int(days)))
        use_demo = self.demo_mode if force_demo is None else force_demo
        if use_demo:
            return build_demo_tokens(days)
        return self.store.get_tokens(days)


def make_handler(app: TriBodyApp) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path) -> None:
            if not path.exists() or not path.is_file():
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(path))
            if path.suffix == ".svg":
                mime = "image/svg+xml"
            elif path.suffix == ".js":
                mime = "application/javascript; charset=utf-8"
            elif path.suffix == ".css":
                mime = "text/css; charset=utf-8"
            elif path.suffix == ".html":
                mime = "text/html; charset=utf-8"
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0 or length > 1_048_576:
                return {}
            raw = self.rfile.read(length)
            try:
                parsed = json.loads(raw.decode("utf-8"))
                return parsed if isinstance(parsed, dict) else {}
            except ValueError:
                return {}

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            demo_q = qs.get("demo", [None])[0]
            force_demo = True if demo_q == "1" else (False if demo_q == "0" else None)

            if path == "/api/health":
                self._send_json({"ok": True, "demo_mode": app.demo_mode, "server_time": utc_now()})
                return
            if path == "/api/state":
                self._send_json(app.snapshot(force_demo=force_demo))
                return
            if path == "/api/orbit":
                self._send_json(app.snapshot(force_demo=force_demo)["orbit"])
                return
            if path == "/api/tokens":
                days = int(qs.get("days", ["7"])[0] or 7)
                self._send_json(app.tokens(days=days, force_demo=force_demo))
                return
            if path == "/api/config":
                self._send_json(load_config(app.data_dir))
                return

            routes = {
                "/": "index.html",
                "/index.html": "index.html",
                "/orbit": "orbit.html",
                "/embed/orbit": "orbit.html",
                "/widget": "widget.html",
                "/favicon.svg": "favicon.svg",
                "/favicon.ico": "favicon.svg",
            }
            if path in routes:
                self._send_file(app.web_dir / routes[path])
                return

            candidate = (app.web_dir / path.lstrip("/")).resolve()
            if str(candidate).startswith(str(app.web_dir.resolve())) and candidate.is_file():
                self._send_file(candidate)
                return

            self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            body = self._read_json_body()
            try:
                if path == "/api/demo/toggle":
                    app.demo_mode = bool(body.get("enabled", not app.demo_mode))
                    self._send_json({"ok": True, "demo_mode": app.demo_mode})
                    return
                if path == "/api/config":
                    save_config(app.data_dir, body)
                    self._send_json({"ok": True, "config": load_config(app.data_dir)})
                    return
                if path == "/api/quotas":
                    updated = app.store.set_quota(
                        role=str(body.get("role", "")),
                        remaining_pct=body.get("remaining_pct"),
                        burn_rate_pct_per_h=body.get("burn_rate_pct_per_h"),
                        window_label=str(body.get("window_label", "5h window")),
                        source=str(body.get("source", "api")),
                        eta_minutes=body.get("eta_minutes"),
                    )
                    self._send_json({"ok": True, "quota": updated})
                    return
                if path == "/api/tasks":
                    task = app.store.create_task(
                        title=str(body.get("title", "")),
                        owner=str(body.get("owner", "hub")),
                        project=str(body.get("project", "default")),
                        notes=str(body.get("notes", "")),
                        track=str(body.get("track", "track2")),
                        status=str(body.get("status", "in_progress")),
                    )
                    self._send_json({"ok": True, "task": task}, HTTPStatus.CREATED)
                    return
                if path == "/api/tasks/update":
                    task = app.store.update_task(
                        str(body.get("task_id", "")),
                        status=body.get("status"),
                        owner=body.get("owner"),
                        notes=body.get("notes"),
                        rework_count=body.get("rework_count"),
                        receipt_verified=body.get("receipt_verified"),
                    )
                    self._send_json({"ok": True, "task": task})
                    return
                if path == "/api/decisions":
                    dec = app.store.create_decision(
                        question=str(body.get("question", "")),
                        options=list(body.get("options", [])),
                        task_id=body.get("task_id"),
                        recommended=body.get("recommended"),
                    )
                    self._send_json({"ok": True, "decision": dec}, HTTPStatus.CREATED)
                    return
                if path == "/api/decisions/resolve":
                    dec = app.store.resolve_decision(
                        str(body.get("decision_id", "")),
                        str(body.get("chosen", "")),
                    )
                    self._send_json({"ok": True, "decision": dec})
                    return
                if path == "/api/sessions":
                    sess = app.store.upsert_session(
                        session_id=str(body.get("session_id", "")),
                        role=str(body.get("role", "executor")),
                        label=str(body.get("label", "")),
                        status=str(body.get("status", "running")),
                        task_id=body.get("task_id"),
                    )
                    self._send_json({"ok": True, "session": sess})
                    return
                if path == "/api/dispatches":
                    ev = app.store.record_dispatch(
                        source=str(body.get("source", "hub")),
                        target=str(body.get("target", "executor")),
                        summary=str(body.get("summary", "")),
                        kind=str(body.get("kind", "dispatch")),
                        status=str(body.get("status", "active")),
                        task_id=body.get("task_id"),
                        receipt_hash=body.get("receipt_hash"),
                    )
                    self._send_json({"ok": True, "event": ev}, HTTPStatus.CREATED)
                    return
                if path == "/api/gates/reserve":
                    res = reserve_advisor_gate(
                        app.store,
                        event_id=str(body.get("event_id", "")),
                        gate=str(body.get("gate", "")),
                        reason=str(body.get("reason", "")),
                    )
                    status = HTTPStatus.OK if res.get("allowed") else HTTPStatus.CONFLICT
                    self._send_json(res, status)
                    return
                if path == "/api/tokens":
                    row = app.store.record_token_day(
                        date_str=str(body.get("date", "")),
                        hub=int(body.get("hub", 0)),
                        executor=int(body.get("executor", 0)),
                        advisor=int(body.get("advisor", 0)),
                    )
                    self._send_json({"ok": True, "row": row})
                    return
            except (ValueError, KeyError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)

    return Handler


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    data_dir: Path | None = None,
    demo_mode: bool = False,
) -> None:
    resolved = resolve_data_dir(data_dir)
    app = TriBodyApp(resolved, demo_mode=demo_mode)
    server = ThreadingHTTPServer((host, port), make_handler(app))
    mode_tag = "DEMO" if demo_mode else "LIVE"
    print(f"TriBody Cockpit [{mode_tag}] listening on http://{host}:{port}")
    print(f"  Full Cockpit : http://{host}:{port}/")
    print(f"  3D Orbit HUD : http://{host}:{port}/orbit")
    print(f"  Mini Widget  : http://{host}:{port}/widget")
    print(f"  Workspace    : {resolved}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down TriBody Cockpit.")
    finally:
        server.server_close()
