# Platform API

A local foundation for a self-service infrastructure control plane. This scaffold
provides strict request-file decoding and baseline Python validation. Resource
contracts, request authentication, quotas, approval and reconciliation are separate
increments. There is no HTTP server, cloud integration or infrastructure executor.

## Development

Use Python 3.10 or newer, from the repository root:

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q --strict-config --strict-markers
python -m ruff check .
python -m ruff format --check .
python -m mypy --strict api tests
```

The decoder accepts local UTF-8 JSON up to 1 MiB, rejects duplicate members,
container nesting beyond 32 levels, nonfinite constants and numeric tokens longer than 64 characters or magnitude
greater than 10^12. It preserves fractional decimals exactly and normalizes
integral numbers such as `1.0` to integers, avoiding binary-float rounding.

CI runs the checks on Python 3.10 and 3.13. `ci-complete` requires the full matrix
result to succeed. All examples must stay synthetic; never include credentials,
account identifiers or real request data.
