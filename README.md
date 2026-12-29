# Platform API

Typed local resource declarations for a self-service infrastructure control plane.
Validate nonproduction compute, database and private-bucket requests against a
versioned JSON Schema, then work with immutable Python values. A local HTTP
prototype binds each request to an explicitly configured principal's team and
environments. It returns validation reports only: no durable submission, quota/
approval evaluation, reconciliation or infrastructure execution is connected.

Detailed references: [resource model](docs/resource-model.md),
[request lifecycle](docs/request-lifecycle.md), [wire schema](schema/README.md),
[HTTP boundary](api/README.md), [policy](policy/README.md), and
[reconciliation](reconcile/README.md).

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

## Local request API

```sh
python examples/request_demo.py
```

This synthetic demo starts a transient listener on `127.0.0.1` with a system-chosen
port, exercises valid/forbidden/unauthenticated requests, then closes it. The public
fixture is for this demo only. No real credentials, existing GitHub tokens or cloud
credentials are read, generated or reused.

`api.server.create_server(authenticator, port=0)` requires an explicit
`api.auth.BearerAuthenticator`. Supply in-memory opaque-token bindings to immutable
`Principal(subject, team, environments)` values. There are no default accounts,
anonymous mode, token issuer, authentication-file loader or automatic listener.
Running `python -m api.server` alone exits without binding. Authenticator bindings
are copied at construction; team/environment claims in a resource body never grant
access. See [the request contract](api/README.md) for supported framing and statuses.

`POST /v1/requests` accepts the resource JSON itself, using one Authorization `Bearer`
header and UTF-8 `application/json`. HTTP 200 returns `request_status: validated_only`,
`admission_evaluated: false` and `execution_enabled: false`. Repeated validation
creates no request ID, persisted request or approval. The same resource schema and
exact JSON decoder serve both the CLI and HTTP path.

The stdlib [HTTP server](https://docs.python.org/3/library/http.server.html) is a
local prototype, without TLS, production hardening, token lifecycle or an external
identity provider. Use synthetic bindings only; do not expose this listener or send
real credentials over it. Browser Origin requests are rejected and no CORS support
is provided. The factory has no external-bind option.

## Make commands

```sh
make help
make apply INPUT=examples/compute.json
make serve
make reconcile
```

Make defaults to help. `apply` validates local input and prints the existing CLI
report; it does not submit, persist or provision anything. `serve` runs the
synthetic transient loopback demo and stops, rather than starting a persistent
service. `reconcile` runs the synthetic proposal/replay demo with zero executed
corrections. These demonstration targets have no real credential or cloud setup.
Use the explicit Python APIs for caller-supplied authentication and evidence.

`PYTHON` selects one executable path, including paths with spaces. `INPUT` selects
the local declaration for apply; it does not change the fixed demo inputs for
serve/reconcile. Failures remain nonzero through Make (typically Make exit 2,
which can differ from the underlying CLI status). No target installs dependencies.
In an environment with development requirements, `make check` runs the commands
below; `format` checks formatting without changing files.

## Development

In the activated environment:

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q --strict-config --strict-markers
python -m ruff check .
python -m ruff format --check .
python -m mypy --strict api policy reconcile examples tests
python tests/check_examples.py
```

Runtime dependencies are in `requirements.txt`; development pins include the same
runtime pin. CI tests Python 3.10 and 3.13, runs lint/format/strict types in a dedicated
job, and checks examples plus HTTP/policy authority contracts in separate runtime-only
jobs. `ci-complete` requires all four job results to succeed.
See [tests/README.md](tests/README.md) for coverage and limits.

## Local quota and review evaluation

```sh
python examples/policy_demo.py
```

The [policy contract](policy/README.md) evaluates declared usage and explicit
per-team/environment rules. It reports eligibility, review requirements, denial or
blocked evidence without enforcing live quotas or executing infrastructure. The
HTTP endpoint remains validation-only and is not connected to this evaluator.

## Offline reconciliation

```sh
python examples/reconcile_demo.py
```

A [bounded reconciliation pass](reconcile/README.md) compares desired and supplied
observed declarations, checks current quota/review context, and proposes changes.
It never executes corrections. The demo explicitly replays projected synthetic
evidence; it does not observe or change infrastructure. HTTP remains validation-only.
