"""Explicit in-memory header-based bindings for the local request prototype."""

from __future__ import annotations

import hmac
import re
from collections.abc import Mapping
from dataclasses import dataclass

from api.resources.models import Environment

ALIAS = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", re.ASCII)
BEARER_SYNTAX = re.compile(r"[A-Za-z0-9._~+/-]+=*", re.ASCII)
ENVIRONMENTS = frozenset({"sandbox", "development", "test"})


@dataclass(frozen=True)
class Principal:
    subject: str
    team: str
    environments: frozenset[Environment]

    def __post_init__(self) -> None:
        for value in (self.subject, self.team):
            if (
                not isinstance(value, str)
                or not 1 <= len(value) <= 32
                or not ALIAS.fullmatch(value)
            ):
                raise ValueError("Invalid local principal configuration.")
        if (
            not isinstance(self.environments, frozenset)
            or not self.environments
            or not self.environments <= ENVIRONMENTS
        ):
            raise ValueError("Invalid local principal configuration.")


class BearerAuthenticator:
    """Snapshot caller-supplied bindings; never issue credentials or load defaults."""

    def __init__(self, bindings: Mapping[str, Principal]) -> None:
        if not 1 <= len(bindings) <= 64:
            raise ValueError("Explicit bounded authentication bindings are required.")
        rows = []
        for opaque, principal in bindings.items():
            if (
                not isinstance(opaque, str)
                or not 32 <= len(opaque) <= 256
                or not BEARER_SYNTAX.fullmatch(opaque)
                or not isinstance(principal, Principal)
            ):
                raise ValueError("Invalid local authentication binding.")
            rows.append((opaque, principal))
        self._bindings = tuple(rows)

    def authenticate(self, header_value: str | None) -> Principal | None:
        if header_value is None or len(header_value) > 263:
            return None
        scheme, separator, opaque = header_value.partition(" ")
        if (
            scheme.lower() != "bearer"
            or separator != " "
            or not 32 <= len(opaque) <= 256
            or not BEARER_SYNTAX.fullmatch(opaque)
        ):
            return None
        matched = None
        for configured, principal in self._bindings:
            if hmac.compare_digest(opaque, configured):
                matched = principal
        return matched
