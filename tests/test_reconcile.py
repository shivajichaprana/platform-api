from __future__ import annotations

import copy
from dataclasses import replace
from typing import Any, cast

import pytest

from api.auth import Principal
from api.resources import ComputeSpec, Resource
from policy.approval import Review, usage_fingerprint
from reconcile.drift import compare
from reconcile.loop import reconcile_once, timestamp
from tests.test_policy import REVIEWER, USER, resource, rules, usage

NOW = "2026-01-02T12:00:00Z"


def snapshot(*items: Resource, **changes: object) -> dict[str, object]:
    result = {**usage(*items), "observed_at": NOW}
    result.update(changes)
    return result


def run(desired: list[Resource], observed: object, **options: Any) -> dict[str, object]:
    return reconcile_once(
        [item.to_document() for item in desired], observed, USER, rules(), as_of=NOW, **options
    )


def test_proposal_then_declared_convergence_without_effects() -> None:
    item = resource()
    source = snapshot()
    before = copy.deepcopy(source)
    report = run([item], source)
    assert report["reconciliation_status"] == "proposed"
    assert report["corrections_executed"] == 0
    assert report["execution_enabled"] is report["admission_evaluated"] is False
    assert source == before
    rows = cast(list[dict[str, object]], report["resources"])
    assert rows[0]["operation"] == "create" and rows[0]["proposed_resource"] == item.to_document()
    projected = snapshot()
    projected["resources"] = report["projected_usage"]
    assert run([item], projected)["reconciliation_status"] == "declared_in_sync"
    assert run([item], source) == report


def test_changed_spec_does_not_duplicate_reference() -> None:
    old = resource()
    wanted = replace(old, spec=replace(cast(ComputeSpec, old.spec), replicas=1))
    assert compare(wanted, old) == {"drift": "changed", "changed_fields": ["spec.replicas"]}
    report = run([wanted], snapshot(old))
    row = cast(list[dict[str, object]], report["resources"])[0]
    assert row["operation"] == "replace" and row["status"] == "proposed"
    assert len(cast(list[object], report["projected_usage"])) == 1
    with pytest.raises(ValueError):
        compare(wanted, resource("bucket"))


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"complete": False}, "incomplete_snapshot"),
        ({"observed_at": "2026-01-02T12:00:01Z"}, "future_snapshot"),
        ({"observed_at": "2026-01-02T11:55:00Z"}, "stale_snapshot"),
    ],
)
def test_unavailable_evidence_suppresses_proposals(change: dict[str, object], reason: str) -> None:
    report = run([resource()], snapshot(**change))
    assert report["reconciliation_status"] == "blocked" and report["blocked_reason"] == reason
    assert report["resources"] == [] and "projected_usage" not in report


def test_missing_and_freshness_boundary() -> None:
    assert run([resource()], None)["blocked_reason"] == "missing_snapshot"
    assert (
        run([resource()], snapshot(observed_at="2026-01-02T11:55:01Z"))["reconciliation_status"]
        == "proposed"
    )


@pytest.mark.parametrize(
    "value",
    [
        "2026-1-02T12:00:00Z",
        "2026-01-02T12:00:00+00:00",
        "2026-01-02T12:00:00.0Z",
        "1999-12-31T12:00:00Z",
        "2026-02-30T12:00:00Z",
        "2026-01-02T12:00:00Z\n",
    ],
)
def test_time_validation(value: str) -> None:
    with pytest.raises(ValueError):
        timestamp(value)


@pytest.mark.parametrize(
    "options",
    [
        {"max_steps": 0},
        {"max_steps": True},
        {"max_steps": 1001},
        {"max_age_seconds": 4},
        {"max_age_seconds": 901},
        {"max_age_seconds": 5.0},
    ],
)
def test_bounded_configuration(options: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        run([], snapshot(), **options)


def test_unique_scoped_catalogs_and_schema() -> None:
    item = resource()
    other = replace(item, metadata=replace(item.metadata, team="other-team"))
    for desired, source in [
        ([item, item], snapshot()),
        ([other], snapshot()),
        ([item], snapshot(item, item)),
        ([item], snapshot(other)),
    ]:
        with pytest.raises(ValueError):
            run(desired, source)
    for change in [{"extra": True}, {"team": "other-team"}, {"complete": 1}, {"resources": [{}]}]:
        with pytest.raises(ValueError):
            run([item], snapshot(**cast(dict[str, object], change)))
    with pytest.raises(ValueError):
        reconcile_once([{}], snapshot(), USER, rules(), as_of=NOW)
    with pytest.raises(ValueError):
        reconcile_once(
            [],
            snapshot(),
            Principal("other", "other-team", frozenset({"sandbox"})),
            rules(),
            as_of=NOW,
        )


def test_batch_projection_prevents_overproposing_and_is_ordered() -> None:
    first = resource(name="a")
    second = resource(name="b")
    policy = replace(rules(), replicas=2)
    report = reconcile_once(
        [second.to_document(), first.to_document()], snapshot(), USER, policy, as_of=NOW
    )
    rows = cast(list[dict[str, object]], report["resources"])
    assert [row["reference"] for row in rows] == [first.reference, second.reference]
    assert [row["status"] for row in rows] == ["proposed", "denied"]
    assert report["reconciliation_status"] == "denied"
    assert report == reconcile_once(
        [first.to_document(), second.to_document()], snapshot(), USER, policy, as_of=NOW
    )


def test_policy_checks_in_sync_and_never_deletes_unmanaged() -> None:
    item = resource()
    unmanaged = resource("bucket")
    report = run([item], snapshot(item, unmanaged))
    assert report["unmanaged"] == [unmanaged.reference]
    assert report["reconciliation_status"] == "unmanaged_present"
    assert len(cast(list[object], report["projected_usage"])) == 2
    policy = replace(rules(), replicas=1)
    report = reconcile_once([item.to_document()], snapshot(item), USER, policy, as_of=NOW)
    assert report["reconciliation_status"] == "denied"


def test_step_cap_never_reports_convergence() -> None:
    report = run([resource(name="a"), resource(name="b")], snapshot(), max_steps=1)
    assert report["reconciliation_status"] == "deferred"
    assert report["counts"] == {"proposed": 1, "deferred": 1}


def test_reviews_bound_to_projected_step_context() -> None:
    database = resource("database")
    review = Review(REVIEWER, "approve", database, rules(), usage_fingerprint(usage()))
    assert run([database], snapshot())["reconciliation_status"] == "requires_review"
    assert (
        run([database], snapshot(), reviews={database.reference: review})["reconciliation_status"]
        == "proposed"
    )
    # Bucket sorts first and changes the projected usage: old approval cannot carry over.
    assert (
        run([database, resource("bucket")], snapshot(), reviews={database.reference: review})[
            "reconciliation_status"
        ]
        == "blocked"
    )
    with pytest.raises(ValueError):
        run([], snapshot(), reviews={database.reference: review})
