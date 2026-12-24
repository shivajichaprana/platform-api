"""Bounded, exact JSON input for local request validation."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import NoReturn

MAX_BYTES = 1024 * 1024
MAX_NUMBER = 10**12
MAX_DEPTH = 32


def reject_constant(value: str) -> NoReturn:
    raise ValueError("Nonfinite JSON numbers are unsupported.")


def number(value: str) -> int | Decimal:
    if len(value) > 64:
        raise ValueError("JSON numeric token is too long.")
    result = Decimal(value)
    if not result.is_finite() or abs(result) > MAX_NUMBER:
        raise ValueError("JSON numeric magnitude is unsupported.")
    return int(result) if result == result.to_integral_value() else result


def unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member.")
        result[key] = value
    return result


def decode_document(payload: bytes) -> object:
    if len(payload) > MAX_BYTES:
        raise ValueError("JSON document exceeds the byte limit.")
    try:
        result: object = json.loads(
            payload.decode("utf-8"),
            object_pairs_hook=unique_pairs,
            parse_int=number,
            parse_float=number,
            parse_constant=reject_constant,
        )
        stack = [(result, 0)]
        while stack:
            value, depth = stack.pop()
            if isinstance(value, (dict, list)):
                if depth >= MAX_DEPTH:
                    raise ValueError("JSON container nesting exceeds the limit.")
                children = value.values() if isinstance(value, dict) else value
                stack.extend((child, depth + 1) for child in children)
        return result
    except (UnicodeError, RecursionError, ArithmeticError) as exc:
        raise ValueError("JSON input cannot be decoded.") from exc


def read_document(path: Path) -> object:
    with path.open("rb") as source:
        return decode_document(source.read(MAX_BYTES + 1))
