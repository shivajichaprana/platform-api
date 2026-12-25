"""Loopback-only HTTP validation prototype. No default identity or executor exists."""

from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import TCPServer

from api.auth import BearerAuthenticator
from api.jsonio import MAX_BYTES
from api.validate import RequestError, validate_request

MAX_HEADER_BYTES = 8192
IO_TIMEOUT_SECONDS = 2.0
AUTH_SCHEME = "Bearer"


class RequestServer(HTTPServer):
    request_queue_size = 8
    authenticator: BearerAuthenticator

    def server_bind(self) -> None:
        # Keep startup local too; HTTPServer's default bind resolves a host name.
        TCPServer.server_bind(self)
        self.server_name = "localhost"
        self.server_port = int(self.server_address[1])

    def handle_error(self, request: object, client_address: object) -> None:
        # Do not emit request data or tracebacks to a shared terminal.
        pass


class RequestHandler(BaseHTTPRequestHandler):
    server: RequestServer
    protocol_version = "HTTP/1.1"
    server_version = "LocalResourceValidator"
    sys_version = ""

    def setup(self) -> None:
        self.request.settimeout(IO_TIMEOUT_SECONDS)
        super().setup()

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _respond(self, status: int, report: dict[str, object]) -> None:
        body = json.dumps(report, sort_keys=True, allow_nan=False).encode("utf-8")
        self.close_connection = True
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 401:
            self.send_header("WWW-Authenticate", f'{AUTH_SCHEME} realm="local-resource-validator"')
        if status == 405:
            self.send_header("Allow", "POST")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _error(self, status: int, code: str) -> None:
        self._respond(
            status, {"error": code, "admission_evaluated": False, "execution_enabled": False}
        )

    def send_error(self, code: int, message: str | None = None, explain: str | None = None) -> None:
        self._error(code, "invalid_http_request")

    def handle_expect_100(self) -> bool:
        self._error(417, "expectation_unsupported")
        return False

    def _one(self, name: str) -> str | None:
        values = self.headers.get_all(name, [])
        if len(values) > 1:
            raise RequestError(400, "ambiguous_headers")
        return values[0] if values else None

    def _handle(self) -> None:
        if sum(len(key) + len(value) + 4 for key, value in self.headers.items()) > MAX_HEADER_BYTES:
            raise RequestError(431, "headers_too_large")
        host = self._one("Host")
        if host not in {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }:
            raise RequestError(421, "host_denied")
        if self.headers.get_all("Origin"):
            raise RequestError(403, "origin_denied")
        if self.path != "/v1/requests":
            raise RequestError(404, "not_found")
        if self.command != "POST":
            raise RequestError(405, "method_not_allowed")
        principal = self.server.authenticator.authenticate(self._one("Authorization"))
        if principal is None:
            raise RequestError(401, "unauthorized")
        if self.headers.get_all("Transfer-Encoding"):
            raise RequestError(400, "transfer_encoding_unsupported")
        if self.headers.get_all("Expect"):
            raise RequestError(417, "expectation_unsupported")
        if self.headers.get_all("Content-Encoding"):
            raise RequestError(415, "content_encoding_unsupported")
        content_type = self._one("Content-Type")
        if content_type is None or content_type.lower() not in {
            "application/json",
            "application/json; charset=utf-8",
        }:
            raise RequestError(415, "content_type_unsupported")
        length_text = self._one("Content-Length")
        if length_text is None:
            raise RequestError(411, "length_required")
        if not re.fullmatch(r"0|[1-9][0-9]{0,6}", length_text):
            raise RequestError(400, "invalid_length")
        length = int(length_text)
        if length > MAX_BYTES:
            raise RequestError(413, "body_too_large")
        payload = self.rfile.read(length)
        if len(payload) != length:
            raise RequestError(400, "incomplete_body")
        self._respond(200, validate_request(payload, principal))

    def do_POST(self) -> None:
        try:
            self._handle()
        except RequestError as exc:
            self._error(exc.status, exc.code)
        except TimeoutError:
            self._error(408, "request_timeout")

    do_GET = do_POST
    do_HEAD = do_POST
    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST
    do_OPTIONS = do_POST


def create_server(authenticator: BearerAuthenticator, *, port: int = 0) -> RequestServer:
    if not isinstance(authenticator, BearerAuthenticator):
        raise ValueError("Explicit authentication configuration is required.")
    if type(port) is not int or not 0 <= port <= 65535:
        raise ValueError("Invalid local port.")
    server = RequestServer(("127.0.0.1", port), RequestHandler, bind_and_activate=False)
    server.authenticator = authenticator
    try:
        server.server_bind()
        server.server_activate()
    except BaseException:
        server.server_close()
        raise
    return server


if __name__ == "__main__":
    raise SystemExit(
        "Use create_server with explicit local authentication; no default server starts."
    )
