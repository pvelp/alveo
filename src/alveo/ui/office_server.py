"""One ephemeral, loopback-only browser session for Interactive Office."""

import json
import math
import secrets
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from socket import socket
from threading import BoundedSemaphore, Event
from time import monotonic
from typing import Any

_ASSETS = {
    "/": ("live_office.html", "text/html"),
    "/room.js": ("pixel_room.js", "text/javascript"),
    "/isometric.js": ("isometric.js", "text/javascript"),
    "/business.js": ("business.js", "text/javascript"),
    "/company.js": ("company.js", "text/javascript"),
    "/office.js": ("live_office.js", "text/javascript"),
    "/office.css": ("live_office.css", "text/css"),
}
_CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
_MAX_BODY = 64 * 1024
_Handler = Callable[[dict[str, Any]], dict[str, Any]]


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError
    return number


class OfficeServer(ThreadingHTTPServer):
    """Bind on construction so the owner can launch the page before serving."""

    timeout = 0.2
    allow_reuse_address = False

    def __init__(self, handler: _Handler, minutes: int = 60) -> None:
        if type(minutes) is not int or not 1 <= minutes <= 480:
            raise ValueError("Choose a session duration from 1 to 480 minutes.")
        self.handler = handler
        self._closed = Event()
        self._slots = BoundedSemaphore(12)
        self._expires = monotonic() + minutes * 60
        self._token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", 0), _Request)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = f"http://{self.host}"

    @property
    def url(self) -> str:
        return f"{self.origin}/#{self._token}"

    def remaining(self) -> float:
        return max(0.0, self._expires - monotonic())

    def active(self) -> bool:
        return not self._closed.is_set() and monotonic() < self._expires

    def authorized(self, value: str) -> bool:
        return value.isascii() and secrets.compare_digest(value, f"Bearer {self._token}")

    def serve(self) -> None:
        try:
            while self.active():
                try:
                    self.handle_request()
                except (OSError, ValueError):
                    # Another thread may close the socket while select is pending.
                    if not self._closed.is_set():
                        raise
        finally:
            self.close()

    def close(self) -> None:
        self._closed.set()
        self._token = ""
        self.server_close()

    def process_request(self, request: socket | tuple[bytes, socket], client_address: Any) -> None:
        assert isinstance(request, socket)
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            request.settimeout(4)
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(
        self, request: socket | tuple[bytes, socket], client_address: Any
    ) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request: socket | tuple[bytes, socket], client_address: Any) -> None:
        # Never log request context, even when a client disconnects mid-response.
        pass


class _Request(BaseHTTPRequestHandler):
    server: OfficeServer

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _respond(self, code: int, data: bytes, mime: str = "application/json") -> None:
        self.send_response_only(code)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Office-Remaining", str(self.server.remaining()))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        # Ignore parser-generated messages, which may contain the raw request.
        self._respond(code, b'{"error":"Office request rejected."}')

    def _allowed(self, *, api: bool) -> bool:
        origins = self.headers.get_all("Origin", [])
        return (
            self.server.active()
            and self.headers.get_all("Host") == [self.server.host]
            and (origins == [self.server.origin] or (not api and not origins))
        )

    def do_GET(self) -> None:
        if not self._allowed(api=False):
            self.send_error(403)
            return
        if self.path not in _ASSETS:
            self.send_error(404)
            return
        name, mime = _ASSETS[self.path]
        self._respond(200, files("alveo.ui").joinpath(name).read_bytes(), mime)

    def _payload(self) -> dict[str, Any]:
        length = self.headers.get("Content-Length", "")
        if (
            "Transfer-Encoding" in self.headers
            or "Content-Encoding" in self.headers
            or self.headers.get_all("Content-Length") != [length]
            or len(length) > 5
            or not length.isascii()
            or not length.isdecimal()
            or not 0 < int(length) <= _MAX_BODY
        ):
            raise ValueError
        data = self.rfile.read(int(length))
        if len(data) != int(length):
            raise ValueError
        obj = json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_finite,
            parse_float=_finite,
        )
        if not isinstance(obj, dict):
            raise ValueError
        return obj

    def do_POST(self) -> None:
        auth = self.headers.get_all("Authorization", [])
        if not self._allowed(api=True) or len(auth) != 1 or not self.server.authorized(auth[0]):
            self.send_error(403)
            return
        if self.path != "/api":
            self.send_error(404)
            return
        if len(self.headers.get_all("Content-Type", [])) != 1 or (
            self.headers.get_content_type() != "application/json"
        ):
            self.send_error(415)
            return
        try:
            payload = self._payload()
        except (ValueError, RecursionError):
            self.send_error(400)
            return
        if not self.server.active():
            self.send_error(403)
            return
        try:
            result = self.server.handler(payload)
            body = json.dumps(result, allow_nan=False).encode()
        except ValueError:
            self.send_error(400)
            return
        except Exception:
            self.send_error(500)
            return
        if not self.server.active():
            self.send_error(403)
            return
        self._respond(200, body)
