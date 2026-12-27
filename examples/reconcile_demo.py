"""Synthetic reconciliation proposals, followed by explicit projected-evidence replay."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.auth import Principal  # noqa: E402
from api.jsonio import read_document  # noqa: E402
from policy.quotas import load_rules  # noqa: E402
from reconcile.loop import reconcile_once  # noqa: E402


def main() -> None:
    principal = Principal("demo-user", "team-demo", frozenset({"sandbox"}))
    rules = load_rules(ROOT / "policy/rules.yaml", principal, "sandbox")
    desired = [read_document(ROOT / "examples/compute.json")]
    observed = {
        "team": "team-demo",
        "environment": "sandbox",
        "complete": True,
        "observed_at": "2026-01-02T12:00:00Z",
        "resources": [],
    }
    result = reconcile_once(desired, observed, principal, rules, as_of="2026-01-02T12:00:00Z")
    assert result["reconciliation_status"] == "proposed"
    assert result["corrections_executed"] == 0 and result["execution_enabled"] is False
    # This replay is supplied synthetic evidence, not the result of a real correction.
    replay = {**observed, "resources": result["projected_usage"]}
    again = reconcile_once(desired, replay, principal, rules, as_of="2026-01-02T12:00:01Z")
    assert again["reconciliation_status"] == "declared_in_sync"
    print(json.dumps(result, indent=2, sort_keys=True))
    print("Synthetic reconciliation contracts passed; zero corrections executed.")


if __name__ == "__main__":
    main()
