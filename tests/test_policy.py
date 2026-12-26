from __future__ import annotations

import copy
import json
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest

from api.auth import Principal
from api.resources import ComputeSpec, Resource, parse_resource
from policy.approval import Review, evaluate_policy, usage_fingerprint
from policy.quotas import Rules, evaluate_quota, load_rules

ROOT = Path(__file__).resolve().parents[1]
USER = Principal("demo-user", "team-demo", frozenset({"sandbox"}))
REVIEWER = Principal("demo-reviewer", "team-demo", frozenset({"sandbox"}))


def resource(kind: str = "compute", name: str | None = None) -> Resource:
    value = json.loads((ROOT / "examples" / f"{kind}.json").read_text())
    if name:
        value["metadata"]["name"] = name
    return parse_resource(value)


def usage(*items: Resource, complete: bool = True) -> dict[str, object]:
    return {
        "team": "team-demo",
        "environment": "sandbox",
        "complete": complete,
        "resources": [item.to_document() for item in items],
    }


def rules() -> Rules:
    return load_rules(ROOT / "policy/rules.yaml", USER, "sandbox")


def review(item: Resource, policy: Rules, snapshot: object) -> Review:
    return Review(REVIEWER, "approve", item, policy, usage_fingerprint(snapshot))


def test_quota_totals_boundary_and_update_replacement() -> None:
    compute, database, bucket = resource(), resource("database"), resource("bucket")
    snapshot = usage(compute, database)
    policy = replace(rules(), resources=3, replicas=2, storage_gib=70)
    result = evaluate_quota(bucket, USER, snapshot, policy)
    assert result["quota_status"] == "within_limit"
    assert result["projected"] == {"resources": 3, "replicas": 2, "storage_gib": 70}
    for field in ["resources", "replicas", "storage_gib"]:
        changed = replace(policy, **{field: getattr(policy, field) - 1})
        assert field in cast(list[str], evaluate_quota(bucket, USER, snapshot, changed)["exceeded"])
    updated = replace(compute, spec=replace(cast(ComputeSpec, compute.spec), replicas=1))
    result = evaluate_quota(updated, USER, usage(compute), rules(), operation="replace")
    assert result["projected"] == {"resources": 1, "replicas": 1, "storage_gib": 0}


@pytest.mark.parametrize(
    "field,value",
    [
        ("resources", 0),
        ("resources", 1001),
        ("replicas", -1),
        ("replicas", 5001),
        ("storage_gib", -1),
        ("storage_gib", 1000001),
        ("review_above_replicas", -1),
        ("review_above_replicas", 6),
        ("replicas", True),
        ("replicas", 1.0),
        ("review_kinds", frozenset({"Unknown"})),
        ("reviewers", frozenset()),
        ("reviewers", frozenset({"bad/name"})),
        ("environment", "production"),
    ],
)
def test_invalid_policy(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        replace(rules(), **cast(dict[str, Any], {field: value}))


@pytest.mark.parametrize("snapshot", [None, {}, {"team": "team-demo"}])
def test_missing_usage(snapshot: object) -> None:
    with pytest.raises(ValueError):
        evaluate_quota(resource(), USER, snapshot, rules())


@pytest.mark.parametrize(
    "field,value",
    [("team", "other-team"), ("environment", "test"), ("complete", 1), ("resources", {})],
)
def test_mismatched_usage(field: str, value: object) -> None:
    snapshot = usage()
    snapshot[field] = value
    with pytest.raises(ValueError):
        evaluate_quota(resource(), USER, snapshot, rules())


def test_incomplete_duplicate_and_operation_guards() -> None:
    item = resource()
    assert evaluate_policy(item, USER, usage(complete=False), rules())["policy_status"] == "blocked"
    assert evaluate_quota(item, USER, usage(item), rules())["reason"] == "already_exists"
    assert (
        evaluate_quota(item, USER, usage(), rules(), operation="replace")["reason"]
        == "missing_replacement_target"
    )
    with pytest.raises(ValueError):
        evaluate_quota(item, USER, usage(item, item), rules())
    with pytest.raises(ValueError):
        evaluate_quota(item, USER, usage(), rules(), operation="delete")
    other = replace(item, metadata=replace(item.metadata, team="other-team"))
    with pytest.raises(ValueError):
        evaluate_quota(item, USER, usage(other), rules())
    with pytest.raises(ValueError):
        evaluate_quota(other, USER, usage(), rules())


def test_review_trigger_threshold_and_exact_binding() -> None:
    item, policy, snapshot = resource("database"), rules(), usage()
    assert evaluate_policy(resource(), USER, snapshot, policy)["policy_status"] == "eligible"
    compute = resource()
    above = replace(compute, spec=replace(cast(ComputeSpec, compute.spec), replicas=3))
    assert evaluate_policy(above, USER, snapshot, policy)["policy_status"] == "requires_review"
    assert evaluate_policy(item, USER, snapshot, policy)["approval_status"] == "required"
    evidence = review(item, policy, snapshot)
    result = evaluate_policy(item, USER, snapshot, policy, review=evidence)
    assert result["policy_status"] == "eligible" and result["approval_status"] == "approved"
    assert result["execution_enabled"] is result["admission_evaluated"] is False
    assert (
        evaluate_policy(item, USER, snapshot, policy, review=replace(evidence, decision="reject"))[
            "policy_status"
        ]
        == "denied"
    )
    for changed in [
        replace(evidence, reviewer=USER),
        replace(evidence, reviewer=Principal("outsider", "team-demo", frozenset({"sandbox"}))),
        replace(
            evidence, reviewer=Principal("demo-reviewer", "other-team", frozenset({"sandbox"}))
        ),
        replace(evidence, reviewer=Principal("demo-reviewer", "team-demo", frozenset({"test"}))),
        replace(evidence, resource=resource()),
        replace(evidence, rules=replace(policy, replicas=11)),
        replace(evidence, operation="replace"),
        replace(evidence, usage_fingerprint=usage_fingerprint(usage(resource()))),
    ]:
        assert (
            evaluate_policy(item, USER, snapshot, policy, review=changed)["policy_status"]
            == "blocked"
        )
    limited = replace(policy, storage_gib=19)
    assert (
        evaluate_policy(item, USER, snapshot, limited, review=review(item, limited, snapshot))[
            "policy_status"
        ]
        == "denied"
    )
    with pytest.raises(ValueError):
        replace(evidence, decision="unknown")


@pytest.mark.parametrize(
    "change", ["version", "extra", "duplicate-list", "unknown", "bool-limit", "unused-invalid"]
)
def test_rules_loader_checks_entire_document(change: str, tmp_path: Path) -> None:
    data = json.loads((ROOT / "policy/rules.yaml").read_text())
    row = data["teams"]["team-demo"]["sandbox"]
    if change == "version":
        data["version"] = True
    elif change == "extra":
        data["extra"] = 1
    elif change == "duplicate-list":
        row["reviewers"] *= 2
    elif change == "unknown":
        row["extra"] = 1
    elif change == "bool-limit":
        row["replicas"] = True
    else:
        data["teams"]["unused"] = {"production": row}
    path = tmp_path / "rules.yaml"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_rules(path, USER, "sandbox")


def test_rules_strict_input_missing_scope_and_no_effects(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    for raw in ["!!python/object:bad {}", "version: 1", '{"version":1,"version":1}', "NaN"]:
        path.write_text(raw)
        with pytest.raises(ValueError):
            load_rules(path, USER, "sandbox")
    with pytest.raises(ValueError):
        load_rules(ROOT / "policy/rules.yaml", USER, "test")
    snapshot = usage(resource("bucket"))
    before = copy.deepcopy(snapshot)
    evaluate_policy(resource(), USER, snapshot, rules())
    assert snapshot == before and list(tmp_path.iterdir()) == [path]
