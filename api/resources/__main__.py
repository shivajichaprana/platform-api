"""Validate one local resource file. No request is submitted or executed."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from api.jsonio import read_document
from api.resources.models import ResourceError, parse_resource


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    args = parser.parse_args()
    try:
        document = read_document(args.input)
    except (OSError, ValueError):
        print("Cannot read supported local JSON input.", file=sys.stderr)
        return 2
    try:
        resource = parse_resource(document)
    except ResourceError:
        print(json.dumps({"valid": False, "error": "invalid_resource", "execution_enabled": False}))
        return 1
    print(
        json.dumps(
            {
                "valid": True,
                "reference": resource.reference,
                "resource": resource.to_document(),
                "execution_enabled": False,
            },
            indent=2,
            sort_keys=True,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
