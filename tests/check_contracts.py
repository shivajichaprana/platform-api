"""Runtime-only HTTP, quota, approval and reconciliation authority checks."""

from __future__ import annotations

import http.client
import json
import sys
import threading
from dataclasses import replace
from pathlib import Path
from typing import cast

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.auth import BearerAuthenticator, Principal  # noqa: E402
from api.jsonio import read_document  # noqa: E402
from api.resources import parse_resource  # noqa: E402
from api.server import create_server  # noqa: E402
from policy.approval import evaluate_policy  # noqa: E402
from policy.quotas import load_rules  # noqa: E402
from reconcile.loop import reconcile_once  # noqa: E402


def main() -> None:
    identity = Principal("demo-user", "team-demo", frozenset({"sandbox"}))
    fixture = "fixture-only-" + "x" * 40
    policy = replace(load_rules(ROOT / "policy/rules.yaml", identity, "sandbox"), resources=1)
    occupied = parse_resource(read_document(ROOT / "examples/bucket.json"))
    occupied = replace(occupied, metadata=replace(occupied.metadata, name="occupied"))
    usage = {
        "team": "team-demo",
        "environment": "sandbox",
        "complete": True,
        "resources": [occupied.to_document()],
    }
    snapshot = {**usage, "observed_at": "2026-01-02T12:00:00Z"}
    with create_server(BearerAuthenticator({fixture: identity})) as server:
        worker = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01})
        worker.start()
        try:
            for kind in ["compute", "database", "bucket"]:
                source = ROOT / "examples" / f"{kind}.json"
                before = source.read_bytes()
                connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                try:
                    fields = {"Content-Type": "application/json"}
                    fields["Authorization"] = "Bearer " + fixture
                    connection.request(
                        "POST",
                        "/v1/requests",
                        body=before,
                        headers=fields,
                    )
                    response = connection.getresponse()
                    report = json.loads(response.read())
                    assert response.status == 200 and report["request_status"] == "validated_only"
                    assert report["admission_evaluated"] is report["execution_enabled"] is False
                finally:
                    connection.close()
                resource = parse_resource(report["resource"])
                decision = evaluate_policy(resource, identity, usage, policy)
                assert decision["policy_status"] == "denied"
                assert cast(dict[str, object], decision["quota"])["quota_status"] == "over_limit"
                result = reconcile_once(
                    [resource.to_document()],
                    snapshot,
                    identity,
                    policy,
                    as_of="2026-01-02T12:00:00Z",
                )
                assert result["reconciliation_status"] == "denied"
                assert result["corrections_executed"] == 0
                assert result["projected_usage"] == usage["resources"]
                assert source.read_bytes() == before
        finally:
            server.shutdown()
            worker.join(timeout=5)
            assert not worker.is_alive()
    print(
        "HTTP/schema/policy/reconciliation contracts passed; listener stopped, execution disabled."
    )


if __name__ == "__main__":
    main()
