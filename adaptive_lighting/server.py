"""Local web server for the live view; needs nothing but the standard library."""

from __future__ import annotations

import json
import os
import socketserver
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .live import LiveSession

HOST = "127.0.0.1"  # Only this computer; the view has no login.
_PORT_ATTEMPTS = 10
_TICK_S = 0.02
_STREAM_INTERVAL_S = 0.05
_MAX_BODY = 4096
_MAX_READ = 65536
_WEB = Path(__file__).with_name("web")
# Fixed types: on Windows the registry may map .js to something else.
_FILES = {
    "/": ("index.html", "text/html"),
    "/app.js": ("app.js", "text/javascript"),
    "/scene.js": ("scene.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


class LiveServer(ThreadingHTTPServer):
    daemon_threads = True
    # On Windows this option would let two programs share one port.
    allow_reuse_address = os.name != "nt"

    def __init__(self, port: int, session: LiveSession) -> None:
        self.session = session
        super().__init__((HOST, port), _Handler)

    def server_bind(self) -> None:
        # HTTPServer looks up the computer's name here, which fails or takes
        # seconds when that name contains letters like Ş or Ğ.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.server_port}/"


class _Handler(BaseHTTPRequestHandler):
    server: LiveServer

    def do_GET(self) -> None:
        path = self.path.split("?")[0]
        if not self._is_local():
            self._send_json(403, {"error": "local access only"})
        elif path in _FILES:
            name, content_type = _FILES[path]
            self._send(200, f"{content_type}; charset=utf-8", (_WEB / name).read_bytes())
        elif path == "/api/setup":
            self._send_json(200, self.server.session.setup())
        elif path == "/api/stream":
            self._stream()
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self) -> None:
        # Other websites cannot send this content type without permission.
        is_json = self.headers.get_content_type() == "application/json"
        length = self.headers.get("Content-Length", "")
        # Read the body even if the request is refused: closing a connection with
        # unread data makes Windows drop the answer as well.
        body = self.rfile.read(min(int(length), _MAX_READ)) if length.isdecimal() else b""
        if not self._is_local() or self.path != "/api/command" or not is_json:
            self._send_json(403, {"error": "not allowed"})
        elif not body or int(length) > _MAX_BODY:
            self._send_json(400, {"error": "invalid length"})
        else:
            try:
                self.server.session.command(json.loads(body))
            except ValueError as error:
                self._send_json(400, {"error": str(error)})
            else:
                self._send_json(200, {"ok": True})

    def _is_local(self) -> bool:
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        return host in (HOST, "localhost")

    def _stream(self) -> None:
        """Server-sent events: the current state about 20 times a second."""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            while True:
                state = json.dumps(self.server.session.state())
                self.wfile.write(f"data: {state}\n\n".encode())
                time.sleep(_STREAM_INTERVAL_S)
        except OSError:
            pass  # The browser closed the page.

    def _send_json(self, status: int, data: Any) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(data).encode())

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # Keep the terminal quiet.


def open_server(port: int, session: LiveSession) -> LiveServer:
    """Listen on ``port`` or, if it is taken, on one of the next ports."""
    for candidate in range(port, port + _PORT_ATTEMPTS):
        try:
            return LiveServer(candidate, session)
        except OSError as error:
            last_error = error
    raise last_error


def _run_clock(session: LiveSession) -> None:
    before = time.monotonic()
    while True:
        time.sleep(_TICK_S)
        now = time.monotonic()
        session.tick(now - before)
        before = now


def serve(session: LiveSession, port: int, open_browser: bool) -> None:
    """Run the live view until Ctrl+C."""
    with open_server(port, session) as server:
        threading.Thread(target=_run_clock, args=(session,), daemon=True).start()
        print(f"Canlı ekran: {server.url}\nKapatmak için Ctrl+C.", flush=True)
        if open_browser:
            webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nKapatıldı.")
