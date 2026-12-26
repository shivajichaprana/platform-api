"""Review-bound local policy decisions. Reviews are trusted caller assertions."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from api.auth import Principal
from api.resources import ComputeSpec, Resource
from policy.quotas import Rules, evaluate_quota


def usage_fingerprint(usage: object) -> str:
    return hashlib.sha256(
        json.dumps(usage, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


@dataclass(frozen=True)
class Review:
    reviewer: Principal
    decision: str
    resource: Resource
    rules: Rules
    usage_fingerprint: str
    operation: str = "create"

    def __post_init__(self) -> None:
        if self.decision not in {"approve", "reject"} or self.operation not in {
            "create",
            "replace",
        }:
            raise ValueError("Unsupported review decision.")


def evaluate_policy(
    resource: Resource,
    principal: Principal,
    usage: object,
    rules: Rules,
    *,
    operation: str = "create",
    review: Review | None = None,
) -> dict[str, object]:
    quota = evaluate_quota(resource, principal, usage, rules, operation=operation)
    required = resource.kind in rules.review_kinds or (
        isinstance(resource.spec, ComputeSpec)
        and resource.spec.replicas > rules.review_above_replicas
    )
    approval = "required" if required else "not_required"
    if review is not None:
        if (
            review.operation != operation
            or review.usage_fingerprint != usage_fingerprint(usage)
            or review.resource != resource
            or review.rules != rules
            or review.reviewer.subject == principal.subject
            or review.reviewer.subject not in rules.reviewers
            or review.reviewer.team != rules.team
            or rules.environment not in review.reviewer.environments
        ):
            approval = "blocked"
        else:
            approval = "approved" if review.decision == "approve" else "rejected"
    if quota["quota_status"] == "blocked" or approval == "blocked":
        status = "blocked"
    elif quota["quota_status"] == "over_limit" or approval == "rejected":
        status = "denied"
    elif approval == "required":
        status = "requires_review"
    else:
        status = "eligible"
    return {
        "policy_status": status,
        "quota": quota,
        "approval_status": approval,
        "review_required": required,
        "policy_evaluated": True,
        "admission_evaluated": False,
        "execution_enabled": False,
    }
