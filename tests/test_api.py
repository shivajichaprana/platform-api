from __future__ import annotations

import http.client
import json
import socket
import subprocess
import sys
import threading
from collections.abc import Iterator
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import cast

import pytest

from api.auth import BearerAuthenticator, Principal
from api.jsonio import MAX_BYTES
from api.resources.models import Environment
from api.server import RequestServer, create_server
from api.validate import RequestError, validate_request

# Public synthetic fixture, not a usable external credential.
FIXTURE = "fixture-only-" + "x" * 40
OTHER = "fixture-only-" + "y" * 40
ROOT = Path(__file__).resolve().parents[1]
PRINCIPAL = Principal("demo-user", "team-demo", frozenset({"sandbox"}))


def payload(kind: str = "compute", *, team: str = "team-demo", env: str = "sandbox") -> bytes:
    document = json.loads((ROOT / "examples" / f"{kind}.json").read_text())
    document["metadata"].update(team=team, environment=env)
    return json.dumps(document).encode()


def authenticator() -> BearerAuthenticator:
    return BearerAuthenticator({FIXTURE: PRINCIPAL})


@pytest.fixture
def server() -> Iterator[RequestServer]:
    with create_server(authenticator()) as instance:
        worker = threading.Thread(target=instance.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:
            yield instance
        finally:
            instance.shutdown()
            worker.join(timeout=5)
            assert not worker.is_alive()


def headers(server: RequestServer, length: int) -> list[tuple[str, str]]:
    return [
        ("Host", f"127.0.0.1:{server.server_port}"),
        ("Authorization", "Bearer " + FIXTURE),
        ("Content-Type", "application/json"),
        ("Content-Length", str(length)),
    ]


def wire(
    server: RequestServer,
    body: bytes = b"",
    *,
    fields: list[tuple[str, str]] | None = None,
    method: str = "POST",
    path: str = "/v1/requests",
    half_close: bool = False,
) -> tuple[int, dict[str, str], bytes]:
    selected = fields if fields is not None else headers(server, len(body))
    request = f"{method} {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in selected)
    with socket.create_connection(("127.0.0.1", server.server_port), timeout=5) as connection:
        connection.sendall(request.encode("ascii") + b"\r\n" + body)
        if half_close:
            connection.shutdown(socket.SHUT_WR)
        response = http.client.HTTPResponse(connection, method=method)
        response.begin()
        return response.status, dict(response.getheaders()), response.read()


def test_explicit_config_snapshot_and_opaque_matching() -> None:
    bindings = {
        FIXTURE: PRINCIPAL,
        OTHER: Principal("other-user", "other-team", frozenset({"test"})),
    }
    auth = BearerAuthenticator(bindings)
    bindings.clear()
    assert auth.authenticate("bEaReR " + FIXTURE) == PRINCIPAL
    other = auth.authenticate("Bearer " + OTHER)
    assert other is not None and other.team == "other-team"
    assert FIXTURE not in repr(auth)
    with pytest.raises(FrozenInstanceError):
        setattr(PRINCIPAL, "team", "other-team")  # noqa: B010


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "Bearer",
        "Basic " + FIXTURE,
        "Bearer <invalid>",
        "Bearer  " + FIXTURE,
        "Bearer " + FIXTURE + " ",
        "Bearer " + FIXTURE.upper(),
        "Bearer " + "é" * 40,
        "Bearer " + "x" * 257,
    ],
)
def test_bad_credentials(value: str | None) -> None:
    assert authenticator().authenticate(value) is None


@pytest.mark.parametrize("opaque", ["", "x" * 31, "x" * 257, "x" * 32 + " ", "é" * 32])
def test_bad_auth_configuration(opaque: str) -> None:
    with pytest.raises(ValueError):
        BearerAuthenticator({opaque: PRINCIPAL})


def test_missing_and_excess_bindings() -> None:
    with pytest.raises(ValueError):
        BearerAuthenticator({})
    with pytest.raises(ValueError):
        BearerAuthenticator({f"fixture-{i:032d}": PRINCIPAL for i in range(65)})


@pytest.mark.parametrize(
    "subject,team,environments",
    [
        ("Bad", "team-demo", frozenset({"sandbox"})),
        ("a\n", "team-demo", frozenset({"sandbox"})),
        ("demo-user", "bad/team", frozenset({"test"})),
        ("demo-user", "team-demo", frozenset()),
        ("demo-user", "team-demo", frozenset({"production"})),
    ],
)
def test_invalid_principal(subject: str, team: str, environments: frozenset[str]) -> None:
    with pytest.raises(ValueError):
        Principal(subject, team, cast(frozenset[Environment], environments))


@pytest.mark.parametrize("kind", ["compute", "database", "bucket"])
def test_validated_only_and_no_persistence(
    kind: str, server: RequestServer, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = list(tmp_path.iterdir())
    body = payload(kind)
    first = wire(server, body)
    second = wire(server, body)
    assert first[0] == second[0] == 200
    report = json.loads(first[2])
    assert report == json.loads(second[2])
    assert report["request_status"] == "validated_only"
    assert report["admission_evaluated"] is report["execution_enabled"] is False
    assert report["resource"] == json.loads(body)
    assert report["reference"] == f"team-demo/sandbox/{kind.capitalize()}/sample-{kind}"
    assert list(tmp_path.iterdir()) == before
    response_headers = first[1]
    assert response_headers["Cache-Control"] == "no-store"
    assert response_headers["Connection"] == "close"
    assert response_headers["X-Content-Type-Options"] == "nosniff"
    assert "Python" not in response_headers["Server"]
    assert "Access-Control-Allow-Origin" not in response_headers
    assert FIXTURE not in first[2].decode()
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("team,environment", [("other-team", "sandbox"), ("team-demo", "test")])
def test_scope_binding(team: str, environment: str, server: RequestServer) -> None:
    status, _, body = wire(server, payload(team=team, env=environment))
    assert status == 403 and json.loads(body)["error"] == "scope_denied"
    assert team not in body.decode() and environment not in body.decode()


def test_wrong_auth_never_reads_body(server: RequestServer) -> None:
    fields = [(k, v) for k, v in headers(server, MAX_BYTES) if k != "Authorization"]
    status, response, body = wire(server, fields=fields)
    assert status == 401 and response["WWW-Authenticate"].startswith("Bearer ")
    assert json.loads(body)["error"] == "unauthorized"


@pytest.mark.parametrize(
    "raw,expected",
    [
        (b"{", 400),
        (b'{"kind":1,"kind":2}', 400),
        (b"NaN", 400),
        (b"\xff", 400),
        (b"{}", 422),
        (b"null", 422),
        (b'{"status":{"approved":true}}', 422),
    ],
)
def test_bad_json_and_resource(raw: bytes, expected: int, server: RequestServer) -> None:
    status, _, body = wire(server, raw)
    assert status == expected
    report = json.loads(body)
    assert report["execution_enabled"] is report["admission_evaluated"] is False
    assert "approved" not in body.decode()


@pytest.mark.parametrize(
    "operation,expected,code",
    [
        ("missing-length", 411, "length_required"),
        ("duplicate-length", 400, "ambiguous_headers"),
        ("bad-length", 400, "invalid_length"),
        ("large-body", 413, "body_too_large"),
        ("transfer", 400, "transfer_encoding_unsupported"),
        ("encoding", 415, "content_encoding_unsupported"),
        ("expect", 417, "expectation_unsupported"),
        ("wrong-type", 415, "content_type_unsupported"),
        ("missing-type", 415, "content_type_unsupported"),
        ("duplicate-type", 400, "ambiguous_headers"),
        ("duplicate-auth", 400, "ambiguous_headers"),
        ("wrong-host", 421, "host_denied"),
        ("missing-host", 421, "host_denied"),
        ("duplicate-host", 400, "ambiguous_headers"),
        ("origin", 403, "origin_denied"),
        ("large-headers", 431, "headers_too_large"),
    ],
)
def test_http_envelope(operation: str, expected: int, code: str, server: RequestServer) -> None:
    fields = headers(server, 0)
    remove = {
        "missing-length": "Content-Length",
        "bad-length": "Content-Length",
        "large-body": "Content-Length",
        "missing-type": "Content-Type",
        "wrong-type": "Content-Type",
        "wrong-host": "Host",
        "missing-host": "Host",
    }
    if operation in remove:
        fields = [(k, v) for k, v in fields if k != remove[operation]]
    extra = {
        "duplicate-length": ("Content-Length", "0"),
        "bad-length": ("Content-Length", "-1"),
        "large-body": ("Content-Length", str(MAX_BYTES + 1)),
        "transfer": ("Transfer-Encoding", "chunked"),
        "encoding": ("Content-Encoding", "gzip"),
        "expect": ("Expect", "100-continue"),
        "wrong-type": ("Content-Type", "text/plain"),
        "duplicate-type": ("Content-Type", "application/json"),
        "duplicate-auth": ("Authorization", "Bearer " + OTHER),
        "wrong-host": ("Host", "untrusted.invalid"),
        "duplicate-host": ("Host", "localhost:1"),
        "origin": ("Origin", "https://untrusted.invalid"),
        "large-headers": ("X-Padding", "a" * 8200),
    }
    if operation in extra:
        fields.append(extra[operation])
    status, _, body = wire(server, fields=fields)
    assert status == expected
    assert json.loads(body)["error"] == code
    assert FIXTURE not in body.decode() and OTHER not in body.decode()


@pytest.mark.parametrize("method", ["GET", "HEAD", "PUT", "DELETE", "PATCH", "OPTIONS"])
def test_only_post(method: str, server: RequestServer) -> None:
    status, response, body = wire(server, method=method)
    assert status == 405 and response["Allow"] == "POST"
    if method == "HEAD":
        assert body == b""
    else:
        assert json.loads(body)["error"] == "method_not_allowed"


@pytest.mark.parametrize(
    "path", ["/", "/v1/requests/", "/v1/requests?untrusted-marker=1", "/%76%31/requests"]
)
def test_exact_route(path: str, server: RequestServer) -> None:
    status, _, body = wire(server, path=path)
    assert status == 404 and "untrusted-marker" not in body.decode()


def test_incomplete_and_timed_out_body(
    server: RequestServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    fields = headers(server, 10)
    status, _, body = wire(server, b"{", fields=fields, half_close=True)
    assert status == 400 and json.loads(body)["error"] == "incomplete_body"
    monkeypatch.setattr("api.server.IO_TIMEOUT_SECONDS", 0.05)
    status, _, body = wire(server, fields=fields)
    assert status == 408 and json.loads(body)["error"] == "request_timeout"


def test_loopback_and_explicit_startup() -> None:
    with create_server(authenticator()) as instance:
        assert instance.server_address[0] == "127.0.0.1"
    for port in [-1, 65536, True]:
        with pytest.raises(ValueError):
            create_server(authenticator(), port=port)
    with pytest.raises(ValueError):
        create_server(cast(BearerAuthenticator, None))


def test_pure_validator_shares_schema_and_exact_numbers() -> None:
    body = payload()
    result = validate_request(body, PRINCIPAL)
    assert result["request_status"] == "validated_only"
    fractional = body.replace(b'"replicas": 2', b'"replicas": 2.00000000000000000001')
    with pytest.raises(RequestError) as error:
        validate_request(fractional, PRINCIPAL)
    assert error.value.status == 422
    with pytest.raises(RequestError) as error:
        validate_request(b" " * (MAX_BYTES + 1), PRINCIPAL)
    assert error.value.status == 413


def test_no_default_server_entrypoint() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "api.server"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=10,
        check=False,
    )
    assert result.returncode != 0 and result.stdout == ""
    assert "no default server starts" in result.stderr


def test_unknown_method_uses_generic_json(
    server: RequestServer, capsys: pytest.CaptureFixture[str]
) -> None:
    status, _, body = wire(server, method="TRACE", path="/untrusted-marker")
    assert status == 501 and json.loads(body)["error"] == "invalid_http_request"
    assert "untrusted-marker" not in body.decode()
    assert capsys.readouterr() == ("", "")
