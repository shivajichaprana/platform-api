# Platform API

Typed local resource declarations for a self-service infrastructure control plane.
Validate nonproduction compute, database and private-bucket requests against a
versioned JSON Schema, then work with immutable Python values. This increment has
no HTTP server, authentication, persistence, quota/approval evaluator, reconciler
or infrastructure executor. Validation never submits or provisions a resource.

## Quick start

Use Python 3.10 or newer, from the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m api.resources examples/compute.json
python -m api.resources examples/database.json
python -m api.resources examples/bucket.json
```

Each synthetic example prints `valid: true`, a normalized resource and a local
reference such as `team-demo/sandbox/Compute/sample-compute`. `execution_enabled`
stays false. Exit 1 means a readable JSON value failed the contract; exit 2 means
unsupported/malformed JSON or a file error. See the [resource contract](schema/README.md)
for exact fields, bounds, decoding limits and authority boundaries.

```python
from pathlib import Path
from api.jsonio import read_document
from api.resources import parse_resource

resource = parse_resource(read_document(Path("examples/compute.json")))
assert resource.reference == "team-demo/sandbox/Compute/sample-compute"
assert resource.to_document()["kind"] == "Compute"
```

The local reference is a declaration key, not an authenticated identity or cloud
allocation. Only sandbox/development/test scopes are accepted. No account values,
credentials, real request data or external image locations belong in examples.

## Development

In the activated environment:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q --strict-config --strict-markers
python -m ruff check .
python -m ruff format --check .
python -m mypy --strict api tests
python tests/check_examples.py
```

Runtime dependencies are in `requirements.txt`; development pins include the same
runtime pin. CI checks Python 3.10 and 3.13 and runs the CLI examples in a separate
job with only runtime dependencies. `ci-complete` requires both results to succeed.
See [tests/README.md](tests/README.md) for coverage and limits.
