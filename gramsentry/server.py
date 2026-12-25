"""Hardened localhost HTTP dashboard & REST API for GramSentry."""

from __future__ import annotations

import json
import mimetypes
import os
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, Optional

from . import __version__
from .antispam import AntiSpamEngine
from .cli import export_logs_content
from .commands import BOT_COMMANDS_MENU
from .config import PRESETS, apply_preset, validate_policy
from .database import ModerationDB
from .moderator import seed_demo_data

WEB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "web"))

MIME_EXTRA = {
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".svg": "image/svg+xml",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
}

DEMO_CHAT_ID = -1002456789012


def _safe_static_path(url_path: str) -> Optional[str]:
    clean = url_path.split("?", 1)[0].split("#", 1)[0]
    if clean in ("/", ""):
        clean = "/index.html"
    rel = os.path.normpath(urllib.parse.unquote(clean).lstrip("/" + chr(92)))
    if rel.startswith("..") or os.path.isabs(rel):
        return None
    full = os.path.abspath(os.path.join(WEB_DIR, rel))
    if not (full == WEB_DIR or full.startswith(WEB_DIR + os.sep)):
        return None
    if not os.path.isfile(full):
        return None
    return full


class _DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address, handler_cls, db: ModerationDB, default_cfg: Dict[str, Any], antispam: AntiSpamEngine):
        super().__init__(server_address, handler_cls)
        self.db = db
        self.default_cfg = default_cfg
        self.antispam = antispam


class GramSentryHandler(BaseHTTPRequestHandler):
    server_version = f"GramSentry/{__version__}"

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_security_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; img-src 'self' data:; font-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self';",
        )

    def _send_bytes(self, status: int, body: bytes, ctype: str, extra: Optional[dict] = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._send_security_headers()
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        self._send_bytes(
            status,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0 or length > 512 * 1024:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        srv: _DashboardServer = self.server  # type: ignore[assignment]

        if parsed.path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "service": "GramSentry", "version": __version__})
            return

        if parsed.path == "/api/overview":
            stats = srv.db.get_stats()
            policy = srv.db.get_policy(DEMO_CHAT_ID, srv.default_cfg)
            logs = srv.db.get_logs(limit=12)
            self._send_json(HTTPStatus.OK, {
                "version": __version__,
                "stats": stats,
                "policy": policy,
                "recent_logs": logs,
                "presets": list(PRESETS.keys()),
                "bot_commands": BOT_COMMANDS_MENU,
            })
            return

        if parsed.path == "/api/logs":
            action = (qs.get("action") or [""])[0]
            search = (qs.get("q") or [""])[0]
            limit = int((qs.get("limit") or ["80"])[0]) if (qs.get("limit") or ["80"])[0].isdigit() else 80
            logs = srv.db.get_logs(limit=limit, action=action, search=search)
            self._send_json(HTTPStatus.OK, {"logs": logs})
            return

        if parsed.path == "/api/rules":
            policy = srv.db.get_policy(DEMO_CHAT_ID, srv.default_cfg)
            self._send_json(HTTPStatus.OK, {"policy": policy, "presets": PRESETS})
            return

        if parsed.path == "/api/export":
            fmt = (qs.get("format") or ["csv"])[0].lower()
            logs = srv.db.get_logs(limit=500)
            body, ctype = export_logs_content(logs, fmt=fmt)
            ext = "json" if fmt == "json" else "csv"
            self._send_bytes(
                HTTPStatus.OK, body, ctype,
                extra={"Content-Disposition": f'attachment; filename="gramsentry-audit.{ext}"'},
            )
            return

        target = _safe_static_path(parsed.path)
        if target is None:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        ext = os.path.splitext(target)[1].lower()
        ctype = MIME_EXTRA.get(ext) or mimetypes.guess_type(target)[0] or "application/octet-stream"
        with open(target, "rb") as fh:
            data = fh.read()
        self._send_bytes(HTTPStatus.OK, data, ctype)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urllib.parse.urlparse(self.path)
        srv: _DashboardServer = self.server  # type: ignore[assignment]
        try:
            body = self._read_json()
        except (ValueError, json.JSONDecodeError):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body."})
            return

        if parsed.path == "/api/rules":
            try:
                if body.get("preset"):
                    cur = srv.db.get_policy(DEMO_CHAT_ID, srv.default_cfg)
                    updated = apply_preset(cur, str(body["preset"]))
                else:
                    cur = srv.db.get_policy(DEMO_CHAT_ID, srv.default_cfg)
                    merged = dict(cur)
                    merged.update(body)
                    if isinstance(body.get("locks"), dict):
                        lk = dict(cur.get("locks", {}))
                        lk.update(body["locks"])
                        merged["locks"] = lk
                    updated = validate_policy(merged)
                saved = srv.db.set_policy(DEMO_CHAT_ID, updated)
                srv.db.log_action(
                    chat_id=DEMO_CHAT_ID, chat_title="Dashboard",
                    username="admin_console", action="COMMAND",
                    reasons=[f"policy_{saved.get('mode', 'custom')}"],
                    snippet="Updated moderation policy via local console",
                )
                self._send_json(HTTPStatus.OK, {"policy": saved})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if parsed.path == "/api/simulate":
            text = str(body.get("text") or "")
            is_fwd = bool(body.get("is_forwarded", False))
            has_media = bool(body.get("has_media", False))
            has_sticker = bool(body.get("has_sticker", False))
            flood_burst = bool(body.get("flood_burst", False))
            policy = srv.db.get_policy(DEMO_CHAT_ID, srv.default_cfg)

            if flood_burst:
                sim_engine = AntiSpamEngine()
                f_max = int(policy.get("flood_max_msgs", 5))
                last_dec = None
                for _ in range(f_max + 1):
                    last_dec = sim_engine.inspect_message(
                        chat_id=0, user_id=99999, text=text, policy=policy,
                        is_forwarded=is_fwd, has_media=has_media, has_sticker=has_sticker,
                    )
                dec = last_dec
            else:
                dec = srv.antispam.inspect_message(
                    chat_id=0, user_id=88888, text=text, policy=policy,
                    is_forwarded=is_fwd, has_media=has_media, has_sticker=has_sticker,
                    stateless=True,
                )
            assert dec is not None
            self._send_json(HTTPStatus.OK, {"decision": dec.to_dict(), "policy_mode": policy.get("mode")})
            return

        if parsed.path == "/api/seed-demo":
            stats = seed_demo_data(srv.db, srv.default_cfg, force=True)
            self._send_json(HTTPStatus.OK, {"stats": stats})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})


def create_server(
    db: ModerationDB,
    default_cfg: Dict[str, Any],
    host: str = "127.0.0.1",
    port: int = 8780,
) -> _DashboardServer:
    return _DashboardServer((host, port), GramSentryHandler, db, default_cfg, AntiSpamEngine())
