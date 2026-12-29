"""Zero-dependency HTTP server for the TriBody Web App, 3D Orbital HUD, and LAN supervision."""

from __future__ import annotations

import ipaddress
import json
import mimetypes
import re
import socket
import threading
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .antigravity import AntigravityMonitor
from .collectors import InboxCollector, collect_local_sessions_metadata
from .config import _configure_console_utf8, load_config, repo_root, resolve_data_dir, update_config
from .demo import build_demo_snapshot, build_demo_tokens
from .orbit import project_orbit
from .routing import evaluate_routing, reserve_advisor_gate
from .store import TriBodyStore, utc_now


_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _reject_json_constant(value: str) -> None:
    # Python accepts NaN and infinities by default, outside the JSON grammar.
    raise ValueError("invalid_json_body")


def _sanitize_config_patch(body: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    cleaned = body.copy()
    ignored_keys: list[str] = []
    if "collectors" in cleaned and not isinstance(cleaned["collectors"], dict):
        raise ValueError("collectors must be an object")
    for key in ("executors", "collectors"):
        if key in cleaned:
            cleaned.pop(key)
            ignored_keys.append(key)
    roles = cleaned.get("roles", {})
    if not isinstance(roles, dict):
        raise ValueError("roles must be an object")
    for role_id, role_patch in roles.items():
        if not isinstance(role_patch, dict):
            raise ValueError(f"roles.{role_id} must be an object")
        for color_key in ("color", "accent"):
            if color_key in role_patch:
                val = role_patch[color_key]
                if not isinstance(val, str) or not _HEX_COLOR_RE.fullmatch(val):
                    raise ValueError(f"roles.{role_id}.{color_key} must be a #RRGGBB hex color")
    return cleaned, sorted(ignored_keys)


def discover_lan_ips() -> list[str]:
    """Return non-loopback IPv4 LAN addresses using Python stdlib only."""
    ips: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith(("127.", "169.254.")):
                ips.append(ip)
    except OSError:
        pass
    resolved_ips: list[str] = []

    def resolve_hostname() -> None:
        try:
            host = socket.gethostname()
            for info in socket.getaddrinfo(host, None, socket.AF_INET):
                ip = info[4][0]
                if ip and not ip.startswith(("127.", "169.254.")) and ip not in resolved_ips:
                    resolved_ips.append(ip)
        except OSError:
            pass

    # Hostname/mDNS resolution can hang offline; never hold up the HTTP response.
    resolver = threading.Thread(target=resolve_hostname, daemon=True)
    resolver.start()
    resolver.join(timeout=0.5)
    if not resolver.is_alive():
        ips.extend(ip for ip in resolved_ips if ip not in ips)
    # A late resolver only touches its private list, not the returned snapshot.
    return ips


class TriBodyApp:
    """Shared application state for the HTTP server."""

    def __init__(
        self,
        data_dir: Path,
        demo_mode: bool = False,
        listen_host: str = "127.0.0.1",
        listen_port: int = 8765,
        read_only_lan: bool = False,
    ) -> None:
        self.data_dir = data_dir
        self.store = TriBodyStore(data_dir)
        self.inbox = InboxCollector(self.store)
        self.web_dir = repo_root() / "web"
        self.assets_dir = repo_root() / "assets"
        self.demo_mode = demo_mode
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.read_only_lan = read_only_lan
        self.monitor = AntigravityMonitor(data_dir)
        self._settings_lock = threading.Lock()

    def configure(self, *, patch: dict | None = None, demo: bool | None = None) -> dict:
        with self._settings_lock:
            if demo is not None:
                self.demo_mode = demo
            config = update_config(self.data_dir, patch) if patch else self.store.get_config()
            self.monitor.configure(config, self.demo_mode)
            return config

    def close(self) -> None:
        self.monitor.configure({}, demo=True)

    def snapshot(self, force_demo: bool | None = None, lang: str | None = None) -> dict[str, Any]:
        use_demo = self.demo_mode if force_demo is None else force_demo
        config = self.store.get_config()
        if use_demo:
            snap = build_demo_snapshot(config, lang=lang)
        else:
            self.inbox.poll()
            collect_local_sessions_metadata(self.store)
            quotas, agy = self.store.quota_snapshot(config)
            auto_sessions = self.monitor.sessions(agy) if not self.demo_mode else []
            if self.demo_mode and agy["enabled"]:
                agy["activity_status"] = "off"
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
                "sessions": self.store.get_sessions() + auto_sessions,
                "antigravity": agy,
                "dispatches": self.store.get_dispatches(limit=24),
                "gates": list(reversed(gates[-20:])),
            }
        snap["orbit"] = project_orbit(snap)
        return snap

    def remote_info(self) -> dict[str, Any]:
        lan_enabled = self.listen_host in ("0.0.0.0", "::", "")
        ips = discover_lan_ips()
        urls = [f"http://{ip}:{self.listen_port}" for ip in ips] if lan_enabled else []
        orbit_urls = [f"http://{ip}:{self.listen_port}/orbit" for ip in ips] if lan_enabled else []
        return {
            "lan_enabled": lan_enabled,
            "read_only_lan": self.read_only_lan,
            "host": self.listen_host,
            "port": self.listen_port,
            "local_url": f"http://127.0.0.1:{self.listen_port}",
            "lan_ips": ips,
            "urls": urls,
            "orbit_urls": orbit_urls,
        }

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

        def _is_loopback(self) -> bool:
            ip = (self.client_address[0] or "").strip()
            address = ipaddress.ip_address(ip)
            if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
                address = address.ipv4_mapped
            return address.is_loopback

        def _allowed_local_hosts(self) -> set[str]:
            port = self.server.server_address[1]
            allowed = {f"{name}:{port}" for name in ("localhost", "127.0.0.1", "[::1]")}
            if port == 80:
                allowed.update({"localhost", "127.0.0.1", "[::1]"})
            return allowed

        def _local_settings(self) -> bool:
            host = self.headers.get("Host", "").strip().lower()
            origin = self.headers.get("Origin", "").strip().lower()
            return (self._is_loopback() and host in self._allowed_local_hosts()
                    and origin in ("", f"http://{host}", f"https://{host}"))

        def _check_post_security(self) -> tuple[bool, int, str]:
            if "Transfer-Encoding" in self.headers:
                return False, HTTPStatus.BAD_REQUEST, "unsupported_transfer_encoding"
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) > 1 or (lengths and not re.fullmatch(r"[0-9]+", lengths[0])):
                return False, HTTPStatus.BAD_REQUEST, "invalid_content_length"
            digits = lengths[0].lstrip("0") if lengths else ""
            # Bound conversion even for headers longer than Python's integer digit limit.
            if len(digits) > 7 or int(digits or "0") > 1_048_576:
                return False, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "payload_too_large"
            length = self._body_length = int(digits or "0")
            content_type = self.headers.get("Content-Type")
            if length > 0 or content_type is not None:
                if (content_type or "").split(";", 1)[0].strip().lower() != "application/json":
                    return False, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "json_content_type_required"
            host = self.headers.get("Host", "").strip().lower()
            if self._is_loopback() and host not in self._allowed_local_hosts():
                return False, HTTPStatus.FORBIDDEN, "invalid_local_host"
            if self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none"):
                return False, HTTPStatus.FORBIDDEN, "cross_site_forbidden"
            if "Origin" in self.headers:
                origin = self.headers["Origin"].strip().lower()
                if origin not in (f"http://{host}", f"https://{host}"):
                    return False, HTTPStatus.FORBIDDEN, "cross_origin_forbidden"
            return True, HTTPStatus.OK, ""

        def _send_security_headers(self, allow_same_origin_frame: bool = False) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if allow_same_origin_frame:
                self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
            else:
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Content-Security-Policy", "frame-ancestors 'none'")

        def end_headers(self) -> None:
            self._send_security_headers(getattr(self, "_allow_frame", False))
            self._allow_frame = False
            super().end_headers()

        def _send_json(self, payload: Any, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, *, allow_frame: bool = False) -> None:
            if not path.exists() or not path.is_file():
                self._send_json({"error": "not_found"}, HTTPStatus.NOT_FOUND)
                return
            mime, _ = mimetypes.guess_type(str(path))
            if path.suffix == ".svg":
                mime = "image/svg+xml"
            elif path.suffix == ".webmanifest":
                mime = "application/manifest+json; charset=utf-8"
            elif path.suffix == ".js":
                mime = "application/javascript; charset=utf-8"
            elif path.suffix == ".css":
                mime = "text/css; charset=utf-8"
            elif path.suffix == ".html":
                mime = "text/html; charset=utf-8"
            data = path.read_bytes()
            self._allow_frame = allow_frame
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(data)

        def _read_json_body(self) -> dict[str, Any]:
            length = self._body_length
            if not length:
                return {}
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("invalid_content_length")
            try:
                parsed = json.loads(raw.decode("utf-8"), parse_constant=_reject_json_constant)
            except (ValueError, RecursionError) as exc:
                raise ValueError("invalid_json_body") from exc
            if not isinstance(parsed, dict):
                raise ValueError("invalid_json_body")
            return parsed

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)
            demo_q = qs.get("demo", [None])[0]
            lang_q = qs.get("lang", [None])[0]
            force_demo = True if demo_q == "1" else (False if demo_q == "0" else None)

            if path == "/api/health":
                self._send_json({
                    "ok": True,
                    "demo_mode": app.demo_mode,
                    "read_only_client": app.read_only_lan and not self._is_loopback(),
                    "server_time": utc_now(),
                })
                return
            if path == "/api/state":
                snap = app.snapshot(force_demo=force_demo, lang=lang_q)
                snap["read_only_client"] = app.read_only_lan and not self._is_loopback()
                snap["can_configure_antigravity"] = self._local_settings() and not (app.demo_mode or snap["is_demo"])
                self._send_json(snap)
                return
            if path == "/api/orbit":
                self._send_json(app.snapshot(force_demo=force_demo, lang=lang_q)["orbit"])
                return
            if path == "/api/remote-info":
                self._send_json(app.remote_info())
                return
            if path == "/api/tokens":
                try:
                    days = int(urllib.parse.parse_qs(parsed.query, keep_blank_values=True).get("days", ["7"])[0])
                except ValueError:
                    self._send_json({"ok": False, "error": "days must be an integer"}, HTTPStatus.BAD_REQUEST)
                    return
                self._send_json(app.tokens(days=days, force_demo=force_demo))
                return
            if path == "/api/config":
                self._send_json(load_config(app.data_dir))
                return
            if path == "/icon-512.png":
                self._send_file(app.assets_dir / "tribody-icon.png")
                return

            routes = {
                "/": "index.html",
                "/index.html": "index.html",
                "/orbit": "orbit.html",
                "/embed/orbit": "orbit.html",
                "/widget": "widget.html",
                "/manifest.webmanifest": "manifest.webmanifest",
                "/favicon.svg": "favicon.svg",
                "/favicon.ico": "favicon.svg",
            }
            if path in routes:
                self._send_file(app.web_dir / routes[path], allow_frame=path in ("/embed/orbit", "/orbit", "/widget"))
                return

            candidate = (app.web_dir / path.lstrip("/")).resolve()
            if candidate.is_relative_to(app.web_dir.resolve()) and candidate.is_file():
                self._send_file(candidate)
                return

            self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            # Unread bodies must never become another request on this connection.
            allowed, status, error = self._check_post_security()
            if not allowed:
                self.close_connection = True
                self._send_json({"ok": False, "error": error}, status)
                return

            # Optional read-only LAN supervision guard: remote devices (e.g., iPad) can monitor freely
            if app.read_only_lan and not self._is_loopback():
                self.close_connection = True
                self._send_json(
                    {"ok": False, "error": "read_only_lan_supervision"},
                    HTTPStatus.FORBIDDEN,
                )
                return

            try:
                body = self._read_json_body()
            except ValueError as exc:
                self.close_connection = True
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            try:
                if path == "/api/demo/toggle":
                    app.configure(demo=bool(body.get("enabled", not app.demo_mode)))
                    self._send_json({"ok": True, "demo_mode": app.demo_mode})
                    return
                if path == "/api/antigravity":
                    if (not self._local_settings() or self.headers.get("X-TriBody-Local") != "1"
                            or app.demo_mode):
                        self._send_json({"ok": False, "error": "local_live_only"}, HTTPStatus.FORBIDDEN)
                        return
                    if type(body.get("enabled")) is not bool:
                        raise ValueError("enabled must be a boolean")
                    app.configure(patch={"collectors": {"antigravity": {"enabled": body["enabled"]}}})
                    self._send_json({"ok": True, "enabled": body["enabled"]})
                    return
                if path == "/api/config":
                    patch, ignored_keys = _sanitize_config_patch(body)
                    response = {"ok": True, "config": app.configure(patch=patch)}
                    if ignored_keys:
                        response["ignored_keys"] = ignored_keys
                    self._send_json(response)
                    return
                if path == "/api/quotas":
                    updated = app.store.set_quota(
                        role=str(body.get("role", "")),
                        remaining_pct=body.get("remaining_pct"),
                        burn_rate_pct_per_h=body.get("burn_rate_pct_per_h"),
                        window_label=str(body.get("window_label", "5h window")),
                        source=str(body.get("source", "api")),
                        eta_minutes=body.get("eta_minutes"),
                        resets_at=body.get("resets_at"),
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
                        stage=body.get("stage"),
                        progress=body.get("progress"),
                        rework_count=body.get("rework_count"),
                        receipt_verified=body.get("receipt_verified"),
                    )
                    self._send_json({"ok": True, "task": task}, HTTPStatus.CREATED)
                    return
                if path == "/api/tasks/update":
                    task = app.store.update_task(
                        str(body.get("task_id", "")),
                        status=body.get("status"),
                        owner=body.get("owner"),
                        stage=body.get("stage"),
                        progress=body.get("progress"),
                        notes=body.get("notes"),
                        rework_count=body.get("rework_count"),
                        receipt_verified=body.get("receipt_verified"),
                    )
                    self._send_json({"ok": True, "task": task})
                    return
                if path == "/api/decisions":
                    dec = app.store.create_decision(
                        question=str(body.get("question", "")),
                        options=body.get("options", []),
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
                        rotation_reason=body.get("rotation_reason"),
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
                        override=bool(body.get("override", False)),
                    )
                    status = HTTPStatus.OK if res.get("allowed") else HTTPStatus.CONFLICT
                    self._send_json(res, status)
                    return
                if path == "/api/tokens":
                    row = app.store.record_token_day(
                        date_str=str(body.get("date", "")),
                        hub=body.get("hub", 0),
                        executor=body.get("executor", 0),
                        advisor=body.get("advisor", 0),
                    )
                    self._send_json({"ok": True, "row": row})
                    return
            except (ValueError, KeyError, TypeError) as exc:
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)

    return Handler


def run_server(
    host: str = "127.0.0.1",
    port: int = 8765,
    data_dir: Path | None = None,
    demo_mode: bool = False,
    read_only_lan: bool = False,
) -> None:
    _configure_console_utf8()
    resolved = resolve_data_dir(data_dir)
    app = TriBodyApp(
        resolved,
        demo_mode=demo_mode,
        listen_host=host,
        listen_port=port,
        read_only_lan=read_only_lan,
    )
    server = ThreadingHTTPServer((host, port), make_handler(app))
    mode_tag = "DEMO" if demo_mode else "LIVE"
    lan_note = " · LAN READ-ONLY" if (host in ("0.0.0.0", "::") and read_only_lan) else (" · LAN" if host in ("0.0.0.0", "::") else "")
    print(f"TriBody Cockpit [{mode_tag}{lan_note}] listening on http://{host}:{port}")
    print(f"  Full Cockpit : http://127.0.0.1:{port}/")
    print(f"  3D Orbit HUD : http://127.0.0.1:{port}/orbit")
    print(f"  Mini Widget  : http://127.0.0.1:{port}/widget")
    if host in ("0.0.0.0", "::"):
        for ip in discover_lan_ips():
            print(f"  iPad / LAN   : http://{ip}:{port}/   (3D Orbit: http://{ip}:{port}/orbit)")
    print(f"  Workspace    : {resolved}")
    try:
        app.configure()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down TriBody Cockpit.")
    finally:
        app.close()
        server.server_close()
