"""Evaluate projected declarations against explicit scoped limits."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import cast

from api.auth import Principal
from api.jsonio import read_document
from api.resources import ComputeSpec, Resource, parse_resource
from api.resources.models import Environment


@dataclass(frozen=True)
class Rules:
    team: str
    environment: Environment
    resources: int
    replicas: int
    storage_gib: int
    review_above_replicas: int
    review_kinds: frozenset[str]
    reviewers: frozenset[str]

    def __post_init__(self) -> None:
        Principal("policy", self.team, frozenset({self.environment}))
        for value, minimum, maximum in [
            (self.resources, 1, 1000),
            (self.replicas, 0, 5000),
            (self.storage_gib, 0, 1000000),
            (self.review_above_replicas, 0, 5),
        ]:
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError("Invalid policy limits.")
        if (
            not isinstance(self.review_kinds, frozenset)
            or not self.review_kinds <= {"Compute", "Database", "Bucket"}
            or not isinstance(self.reviewers, frozenset)
            or not 1 <= len(self.reviewers) <= 32
        ):
            raise ValueError("Invalid review configuration.")
        for name in self.reviewers:
            Principal(name, self.team, frozenset({self.environment}))


def load_rules(path: Path, principal: Principal, environment: Environment) -> Rules:
    """Read the strict JSON subset of YAML 1.2; never resolve YAML tags or includes."""
    value = read_document(path)
    if not isinstance(value, dict) or set(value) != {"version", "teams"}:
        raise ValueError("Invalid policy document.")
    if type(value["version"]) is not int or value["version"] != 1:
        raise ValueError("Unsupported policy version.")
    teams = value["teams"]
    if not isinstance(teams, dict) or not 1 <= len(teams) <= 32:
        raise ValueError("Invalid policy teams.")
    selected = None
    for team, environments in teams.items():
        if not isinstance(environments, dict) or not 1 <= len(environments) <= 3:
            raise ValueError("Invalid policy scope.")
        for env, row in environments.items():
            if not isinstance(row, dict) or set(row) != {
                "resources",
                "replicas",
                "storage_gib",
                "review_above_replicas",
                "review_kinds",
                "reviewers",
            }:
                raise ValueError("Invalid policy fields.")
            for key in ["review_kinds", "reviewers"]:
                entries = row[key]
                if (
                    not isinstance(entries, list)
                    or not all(isinstance(x, str) for x in entries)
                    or len(entries) != len(set(entries))
                ):
                    raise ValueError("Invalid policy list.")
            rules = Rules(
                team,
                cast(Environment, env),
                row["resources"],
                row["replicas"],
                row["storage_gib"],
                row["review_above_replicas"],
                frozenset(row["review_kinds"]),
                frozenset(row["reviewers"]),
            )
            if team == principal.team and env == environment and env in principal.environments:
                selected = rules
    if selected is None:
        raise ValueError("No explicit policy for principal scope.")
    return selected


def evaluate_quota(
    resource: Resource,
    principal: Principal,
    usage: object,
    rules: Rules,
    *,
    operation: str = "create",
) -> dict[str, object]:
    # Revalidate directly constructed values and retain the existing scope boundary.
    request = parse_resource(resource.to_document())
    if (
        request.metadata.team != principal.team
        or request.metadata.team != rules.team
        or request.metadata.environment != rules.environment
        or request.metadata.environment not in principal.environments
    ):
        raise ValueError("Policy scope mismatch.")
    if operation not in {"create", "replace"}:
        raise ValueError("Unsupported operation.")
    if not isinstance(usage, dict) or set(usage) != {
        "team",
        "environment",
        "complete",
        "resources",
    }:
        raise ValueError("Invalid usage snapshot.")
    if (
        usage["team"] != rules.team
        or usage["environment"] != rules.environment
        or type(usage["complete"]) is not bool
        or not isinstance(usage["resources"], list)
        or len(usage["resources"]) > 1000
    ):
        raise ValueError("Invalid usage context.")
    existing = {}
    for document in usage["resources"]:
        item = parse_resource(document)
        if (
            item.metadata.team != rules.team
            or item.metadata.environment != rules.environment
            or item.reference in existing
        ):
            raise ValueError("Mixed scope or duplicate usage.")
        existing[item.reference] = item
    reason = None
    if usage["complete"] is not True:
        reason = "incomplete_usage"
    elif operation == "create" and request.reference in existing:
        reason = "already_exists"
    elif operation == "replace" and request.reference not in existing:
        reason = "missing_replacement_target"
    limits = {
        "resources": rules.resources,
        "replicas": rules.replicas,
        "storage_gib": rules.storage_gib,
    }
    if reason:
        return {"quota_status": "blocked", "reason": reason, "projected": None, "limits": limits}
    existing[request.reference] = request
    totals = {"resources": len(existing), "replicas": 0, "storage_gib": 0}
    for item in existing.values():
        if isinstance(item.spec, ComputeSpec):
            totals["replicas"] += item.spec.replicas
        else:
            totals["storage_gib"] += item.spec.storage_gib
    exceeded = [name for name in limits if totals[name] > limits[name]]
    return {
        "quota_status": "over_limit" if exceeded else "within_limit",
        "projected": totals,
        "limits": limits,
        "exceeded": exceeded,
    }
