"""Bounded deterministic pass that proposes policy-checked corrections."""

from __future__ import annotations

import re
from datetime import datetime
from typing import cast

from api.auth import Principal
from policy.approval import Review, evaluate_policy
from policy.quotas import Rules
from reconcile.drift import catalog, compare
from reconcile.status import summarize


def timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value
    ):
        raise ValueError("Use canonical second-resolution UTC time.")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")


def reconcile_once(
    desired: object,
    snapshot: object,
    principal: Principal,
    rules: Rules,
    *,
    as_of: str,
    max_age_seconds: int = 300,
    max_steps: int = 1000,
    reviews: dict[str, Review] | None = None,
) -> dict[str, object]:
    now = timestamp(as_of)
    if (
        type(max_age_seconds) is not int
        or not 5 <= max_age_seconds <= 900
        or type(max_steps) is not int
        or not 1 <= max_steps <= 1000
    ):
        raise ValueError("Invalid reconciliation bounds.")
    if rules.team != principal.team or rules.environment not in principal.environments:
        raise ValueError("Principal and policy scope mismatch.")
    targets = catalog(desired, rules.team, rules.environment)
    evidence = dict(reviews or {})
    if not set(evidence) <= set(targets):
        raise ValueError("Review supplied for an unknown desired reference.")
    if snapshot is None:
        return summarize([], [], blocked_reason="missing_snapshot")
    if not isinstance(snapshot, dict) or set(snapshot) != {
        "team",
        "environment",
        "complete",
        "observed_at",
        "resources",
    }:
        raise ValueError("Invalid observed snapshot.")
    if (
        snapshot["team"] != rules.team
        or snapshot["environment"] != rules.environment
        or type(snapshot["complete"]) is not bool
    ):
        raise ValueError("Invalid snapshot scope or completeness.")
    observed = catalog(snapshot["resources"], rules.team, rules.environment)
    observed_at = timestamp(cast(str, snapshot["observed_at"]))
    reason = None
    if snapshot["complete"] is not True:
        reason = "incomplete_snapshot"
    elif observed_at > now:
        reason = "future_snapshot"
    elif (now - observed_at).total_seconds() >= max_age_seconds:
        reason = "stale_snapshot"
    if reason:
        return summarize([], [], blocked_reason=reason)
    unmanaged = sorted(set(observed) - set(targets))
    # Project preceding proposals solely to prevent over-proposing the same capacity.
    projected = dict(observed)
    rows: list[dict[str, object]] = []
    for index, reference in enumerate(sorted(targets)):
        wanted = targets[reference]
        drift = compare(wanted, observed.get(reference))
        row: dict[str, object] = {"reference": reference, **drift}
        if index >= max_steps:
            row["status"] = "deferred"
        else:
            operation = "replace" if reference in observed else "create"
            usage = {
                "team": rules.team,
                "environment": rules.environment,
                "complete": True,
                "resources": [projected[key].to_document() for key in sorted(projected)],
            }
            policy = evaluate_policy(
                wanted, principal, usage, rules, operation=operation, review=evidence.get(reference)
            )
            row["policy"] = policy
            if policy["policy_status"] == "eligible":
                if drift["drift"] == "in_sync":
                    row["status"] = "in_sync"
                else:
                    row.update(
                        status="proposed",
                        operation=operation,
                        proposed_resource=wanted.to_document(),
                    )
                    projected[reference] = wanted
            else:
                row["status"] = policy["policy_status"]
        rows.append(row)
    result = summarize(rows, unmanaged)
    result["projected_usage"] = [projected[key].to_document() for key in sorted(projected)]
    return result
