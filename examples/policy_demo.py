"""Synthetic policy decisions without admission or infrastructure side effects."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from api.auth import Principal  # noqa: E402
from api.jsonio import read_document  # noqa: E402
from api.resources import parse_resource  # noqa: E402
from policy.approval import Review, evaluate_policy, usage_fingerprint  # noqa: E402
from policy.quotas import load_rules  # noqa: E402


def main() -> None:
    user = Principal("demo-user", "team-demo", frozenset({"sandbox"}))
    reviewer = Principal("demo-reviewer", "team-demo", frozenset({"sandbox"}))
    rules = load_rules(ROOT / "policy/rules.yaml", user, "sandbox")
    item = parse_resource(read_document(ROOT / "examples/database.json"))
    usage = {"team": "team-demo", "environment": "sandbox", "complete": True, "resources": []}
    pending = evaluate_policy(item, user, usage, rules)
    assert pending["policy_status"] == "requires_review"
    review = Review(reviewer, "approve", item, rules, usage_fingerprint(usage))
    approved = evaluate_policy(item, user, usage, rules, review=review)
    assert approved["policy_status"] == "eligible"
    assert approved["admission_evaluated"] is approved["execution_enabled"] is False
    print(json.dumps(approved, sort_keys=True, indent=2))
    print("Synthetic quota/review contracts passed; execution stays disabled.")


if __name__ == "__main__":
    main()
