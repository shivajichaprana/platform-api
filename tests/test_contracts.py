from __future__ import annotations

import copy
import json
from dataclasses import replace
from typing import cast

import pytest

from api.resources import BucketSpec, DatabaseSpec
from api.validate import validate_request
from policy.approval import Review, evaluate_policy, usage_fingerprint
from reconcile.loop import reconcile_once
from tests.check_contracts import main
from tests.test_policy import REVIEWER, USER, resource, rules, usage
from tests.test_reconcile import NOW, snapshot


def test_live_runtime_contract_pipeline() -> None:
    main()


@pytest.mark.parametrize("kind", ["compute", "database", "bucket"])
@pytest.mark.parametrize("complete", [False, True])
def test_validation_does_not_imply_policy_or_reconciliation(kind: str, complete: bool) -> None:
    item = resource(kind)
    payload = json.dumps(item.to_document()).encode()
    assert validate_request(payload, USER)["request_status"] == "validated_only"
    policy = replace(rules(), resources=1)
    occupied = resource("bucket", name="occupied")
    evidence = usage(occupied, complete=complete)
    before = copy.deepcopy(evidence)
    decision = evaluate_policy(item, USER, evidence, policy)
    assert decision["policy_status"] == ("denied" if complete else "blocked")
    observed = {**evidence, "observed_at": NOW}
    report = reconcile_once([item.to_document()], observed, USER, policy, as_of=NOW)
    assert report["reconciliation_status"] == ("denied" if complete else "blocked")
    assert report["execution_enabled"] is False and report["corrections_executed"] == 0
    assert evidence == before


@pytest.mark.parametrize("kind", ["database", "bucket"])
@pytest.mark.parametrize("cap_delta", [-1, 0, 1])
def test_storage_projection_and_reconcile_agree(kind: str, cap_delta: int) -> None:
    item = resource(kind)
    storage = cast(DatabaseSpec | BucketSpec, item.spec).storage_gib
    policy = replace(rules(), storage_gib=storage + cap_delta, review_kinds=frozenset())
    result = evaluate_policy(item, USER, usage(), policy)
    report = reconcile_once([item.to_document()], snapshot(), USER, policy, as_of=NOW)
    assert result["policy_status"] == ("denied" if cap_delta < 0 else "eligible")
    assert report["reconciliation_status"] == ("denied" if cap_delta < 0 else "proposed")


@pytest.mark.parametrize("change", ["resource", "rules", "usage", "operation"])
def test_review_cannot_cross_request_context(change: str) -> None:
    item = resource("database")
    policy = rules()
    evidence = usage()
    approval = Review(REVIEWER, "approve", item, policy, usage_fingerprint(evidence))
    if change == "resource":
        item = replace(item, spec=replace(cast(DatabaseSpec, item.spec), storage_gib=21))
    elif change == "rules":
        policy = replace(policy, storage_gib=199)
    elif change == "usage":
        evidence = usage(resource("bucket"))
    else:
        approval = replace(approval, operation="replace")
    assert (
        evaluate_policy(item, USER, evidence, policy, review=approval)["policy_status"] == "blocked"
    )
    observed = {**evidence, "observed_at": NOW}
    result = reconcile_once(
        [item.to_document()], observed, USER, policy, as_of=NOW, reviews={item.reference: approval}
    )
    assert result["reconciliation_status"] == "blocked"
    assert result["projected_usage"] == evidence["resources"]


@pytest.mark.parametrize("seconds", [0, 1, 299, 300, 301])
def test_reconcile_freshness_independent_of_validated_request(seconds: int) -> None:
    from datetime import timedelta

    from reconcile.loop import timestamp

    item = resource()
    as_of = (timestamp(NOW) + timedelta(seconds=seconds)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert (
        validate_request(json.dumps(item.to_document()).encode(), USER)["execution_enabled"]
        is False
    )
    report = reconcile_once([item.to_document()], snapshot(), USER, rules(), as_of=as_of)
    assert report["reconciliation_status"] == ("blocked" if seconds >= 300 else "proposed")
