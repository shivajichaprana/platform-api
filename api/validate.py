"""Validate a resource request and bind it to an already-authenticated principal."""

from __future__ import annotations

from api.auth import Principal
from api.jsonio import MAX_BYTES, decode_document
from api.resources import ResourceError, parse_resource


class RequestError(ValueError):
    def __init__(self, status: int, code: str) -> None:
        super().__init__(code)
        self.status = status
        self.code = code


def validate_request(payload: bytes, principal: Principal) -> dict[str, object]:
    if not isinstance(principal, Principal):
        raise RequestError(401, "unauthorized")
    if len(payload) > MAX_BYTES:
        raise RequestError(413, "body_too_large")
    try:
        document = decode_document(payload)
    except ValueError as exc:
        raise RequestError(400, "invalid_json") from exc
    try:
        resource = parse_resource(document)
    except ResourceError as exc:
        raise RequestError(422, "invalid_resource") from exc
    if (
        resource.metadata.team != principal.team
        or resource.metadata.environment not in principal.environments
    ):
        raise RequestError(403, "scope_denied")
    return {
        "request_status": "validated_only",
        "reference": resource.reference,
        "resource": resource.to_document(),
        "admission_evaluated": False,
        "execution_enabled": False,
    }
