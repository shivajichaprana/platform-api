"""Compare normalized resource declarations without side effects."""

from __future__ import annotations

from api.resources import Resource, parse_resource


def catalog(documents: object, team: str, environment: str) -> dict[str, Resource]:
    if not isinstance(documents, list) or len(documents) > 1000:
        raise ValueError("Invalid bounded resource catalog.")
    result: dict[str, Resource] = {}
    for document in documents:
        item = parse_resource(document)
        if (
            item.metadata.team != team
            or item.metadata.environment != environment
            or item.reference in result
        ):
            raise ValueError("Mixed scope or duplicate resource reference.")
        result[item.reference] = item
    return result


def compare(desired: Resource, observed: Resource | None) -> dict[str, object]:
    desired = parse_resource(desired.to_document())
    if observed is None:
        return {"drift": "missing", "changed_fields": ["spec"]}
    observed = parse_resource(observed.to_document())
    if observed.reference != desired.reference:
        raise ValueError("Drift comparison requires the same reference.")
    wanted = desired.to_document()["spec"]
    current = observed.to_document()["spec"]
    assert isinstance(wanted, dict) and isinstance(current, dict)
    fields = sorted(key for key in wanted if wanted[key] != current.get(key))
    return {
        "drift": "changed" if fields else "in_sync",
        "changed_fields": ["spec." + key for key in fields],
    }
