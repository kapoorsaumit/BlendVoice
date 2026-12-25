"""Tiny opt-in localhost HTTP bridge between the web input bar (web/) and the agent.

Binds 127.0.0.1 only. Disabled by default: start it explicitly with
BLENDVOICE_BRIDGE=1 (or --bridge with that env set). Endpoints:
  GET  /health                    -> {"ok": true, "state": ...}
  POST /task   {"text": "..."}    -> hands the text to the running agent

Security (B17):
  - requires Content-Type: application/json
  - rejects any Origin that is not localhost/127.0.0.1 (no-Origin requests are
    accepted only with the per-session token, so curl/tests can use the token)
  - requires a random per-session token in X-BlendVoice-Token or
    Authorization: Bearer <token>; the token is stored for the test harness in
    %USERPROFILE%\\.blendvoice\\bridge-token.txt (BLENDVOICE_BRIDGE_TOKEN_FILE
    overrides the path) and is never printed/logged.
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


def is_allowed_origin(origin: str) -> bool:
    """Only localhost origins (http/https, any port) may call the bridge from a browser."""
    if not origin:
        return False
    try:
        u = urlparse(origin)
    except Exception:
        return False
    if u.scheme not in ("http", "https"):
        return False
    host = (u.hostname or "").lower()
    return host in ("localhost", "127.0.0.1", "::1") and (u.path in ("", "/"))


def is_json_content_type(ct: str | None) -> bool:
    media = str(ct or "").split(";", 1)[0].strip().lower()
    return media == "application/json"


def token_matches(provided: str | None, expected: str | None) -> bool:
    if not provided or not expected:
        return False
    return hmac.compare_digest(str(provided), str(expected))


def bridge_enabled() -> bool:
    return os.environ.get("BLENDVOICE_BRIDGE", "0").strip().lower() in ("1", "true", "on", "yes")


class Bridge:
    def __init__(
        self,
        agent: Any,
        host: str = "127.0.0.1",
        port: int | None = None,
        token: str | None = None,
        token_path: str | Path | None = None,
    ):
        self.agent = agent
        self.host = host
        if port is None:
            try:
                port = int(os.environ.get("BLENDVOICE_BRIDGE_PORT", "8765"))
            except ValueError:
                port = 8765
        self.port = port
        self.token = str(token) if token else secrets.token_urlsafe(32)
        if token_path is None:
            envp = os.environ.get("BLENDVOICE_BRIDGE_TOKEN_FILE", "").strip()
            if envp:
                token_path = Path(envp)
            else:
                data_dir = getattr(getattr(agent, "config", None), "data_dir", None) or (Path.home() / ".blendvoice")
                token_path = Path(data_dir) / "bridge-token.txt"
        self.token_path = Path(token_path)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def _write_token_file(self) -> None:
        self.token_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.token_path.with_suffix(self.token_path.suffix + ".tmp")
        tmp.write_text(self.token + "\n", encoding="utf-8")
        try:
            os.replace(tmp, self.token_path)
        except Exception:
            self.token_path.write_text(self.token + "\n", encoding="utf-8")
            try:
                tmp.unlink()
            except Exception:
                pass

    def start(self) -> bool:
        if not bridge_enabled():
            self.error = "disabled by default (set BLENDVOICE_BRIDGE=1 to enable)"
            return False
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # silence default stderr logging
                return

            def _origin(self) -> str:
                return (self.headers.get("Origin") or "").strip()

            def _cors(self) -> None:
                origin = self._origin()
                if origin and is_allowed_origin(origin):
                    self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, X-BlendVoice-Token, Authorization")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

            def _send(self, code: int, obj: dict) -> None:
                body = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self._cors()
                self.end_headers()
                try:
                    self.wfile.write(body)
                except Exception:
                    pass

            def _provided_token(self) -> str:
                t = (self.headers.get("X-BlendVoice-Token") or "").strip()
                if t:
                    return t
                auth = (self.headers.get("Authorization") or "").strip()
                if auth.lower().startswith("bearer "):
                    return auth[7:].strip()
                return ""

            def do_OPTIONS(self):
                origin = self._origin()
                if origin and not is_allowed_origin(origin):
                    self._send(403, {"ok": False, "error": "origin not allowed"})
                    return
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self._cors()
                self.end_headers()

            def do_GET(self):
                if self.path.split("?")[0] == "/health":
                    self._send(200, {"ok": True, "app": "blendvoice", "state": getattr(bridge.agent, "state", "")})
                else:
                    self._send(404, {"ok": False, "error": "not found"})

            def do_POST(self):
                if self.path.split("?")[0] not in ("/task", "/text"):
                    self._send(404, {"ok": False, "error": "not found"})
                    return
                origin = self._origin()
                if origin and not is_allowed_origin(origin):
                    self._send(403, {"ok": False, "error": "origin not allowed"})
                    return
                if not token_matches(self._provided_token(), bridge.token):
                    # No Origin is accepted ONLY with the valid per-session token.
                    self._send(401, {"ok": False, "error": "missing or invalid bridge token"})
                    return
                if not is_json_content_type(self.headers.get("Content-Type")):
                    self._send(415, {"ok": False, "error": "Content-Type must be application/json"})
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > 100_000:
                        raise ValueError("bad length")
                    data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
                    if not isinstance(data, dict):
                        raise ValueError("body must be a JSON object")
                except Exception:
                    self._send(400, {"ok": False, "error": "send JSON like {\"text\": \"...\"}"})
                    return
                text = " ".join(str(data.get("text") or "").split())
                if not text:
                    self._send(400, {"ok": False, "error": "empty text"})
                    return
                try:
                    bridge.agent.submit_text(text)
                except Exception as exc:
                    self._send(500, {"ok": False, "error": str(exc)[:200]})
                    return
                self._send(200, {"ok": True, "text": text, "state": getattr(bridge.agent, "state", "")})

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
            self._server.daemon_threads = True
            self.port = int(self._server.server_address[1])
            self._write_token_file()
        except Exception as exc:
            self.error = str(exc)
            self._server = None
            return False
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True, name="blendvoice-bridge")
        self._thread.start()
        return True

    def stop(self) -> None:
        srv, self._server = self._server, None
        if srv is not None:
            if self._thread is not None and self._thread.is_alive():
                try:
                    srv.shutdown()
                except Exception:
                    pass
            try:
                srv.server_close()
            except Exception:
                pass
