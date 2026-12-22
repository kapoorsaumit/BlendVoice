"""Tiny localhost HTTP bridge between the web input bar (web/) and the agent.

Binds 127.0.0.1 only. Endpoints:
  GET  /health                    -> {"ok": true, "state": ...}
  POST /task   {"text": "..."}    -> hands the text to the running agent
                                     (same as typing into the overlay: new task,
                                     answer, correction or local command)

The Vite dev server (http://localhost:5173) calls it from the browser, so CORS
is allowed for localhost origins. Disable with BLENDVOICE_BRIDGE=0; choose a
port with BLENDVOICE_BRIDGE_PORT (default 8765).
"""

from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


class Bridge:
    def __init__(self, agent: Any, host: str = "127.0.0.1", port: int | None = None):
        self.agent = agent
        self.host = host
        if port is None:
            try:
                port = int(os.environ.get("BLENDVOICE_BRIDGE_PORT", "8765"))
            except ValueError:
                port = 8765
        self.port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.error: str | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    def start(self) -> bool:
        if os.environ.get("BLENDVOICE_BRIDGE", "1").strip().lower() in ("0", "off", "false", "no"):
            return False
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # silence default stderr logging
                return

            def _cors(self) -> None:
                origin = self.headers.get("Origin") or ""
                allow = origin if origin.startswith(("http://localhost:", "http://127.0.0.1:", "https://localhost:")) else "http://localhost:5173"
                self.send_header("Access-Control-Allow-Origin", allow)
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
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

            def do_OPTIONS(self):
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
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > 100_000:
                        raise ValueError("bad length")
                    data = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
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