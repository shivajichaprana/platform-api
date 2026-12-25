"""Synthetic loopback request demo. No real credentials or persistent listener."""

from __future__ import annotations

import http.client
import json
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.auth import BearerAuthenticator, Principal  # noqa: E402
from api.server import create_server  # noqa: E402


def main() -> None:
    # Public fixture used only by this transient, loopback-only demonstration.
    fixture = "fixture-only-" + "x" * 40
    identity = Principal("demo-user", "team-demo", frozenset({"sandbox"}))
    auth = BearerAuthenticator({fixture: identity})
    with create_server(auth) as server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:

            def post(body: bytes, authorized: bool) -> tuple[int, dict[str, object]]:
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    headers = {"Content-Type": "application/json"}
                    if authorized:
                        headers["Authorization"] = "Bearer " + fixture
                    connection.request("POST", "/v1/requests", body=body, headers=headers)
                    response = connection.getresponse()
                    report = json.loads(response.read())
                    assert isinstance(report, dict)
                    return response.status, report
                finally:
                    connection.close()

            source = ROOT / "examples/compute.json"
            before = source.read_bytes()
            status, report = post(before, True)
            assert status == 200 and report["request_status"] == "validated_only"
            assert report["admission_evaluated"] is report["execution_enabled"] is False
            print(json.dumps(report, indent=2, sort_keys=True))
            document = json.loads(before)
            document["metadata"]["team"] = "other-team"
            status, denied = post(json.dumps(document).encode(), True)
            assert status == 403 and denied["error"] == "scope_denied"
            status, denied = post(before, False)
            assert status == 401 and denied["error"] == "unauthorized"
            assert source.read_bytes() == before
        finally:
            server.shutdown()
            worker.join(timeout=5)
            assert not worker.is_alive()
    print("Synthetic HTTP contracts passed; local listener stopped and execution stays disabled.")


if __name__ == "__main__":
    main()
