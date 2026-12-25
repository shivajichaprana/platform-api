# Local request contract

`create_server(BearerAuthenticator(...), port=0)` creates a loopback-only listener.
The caller owns `serve_forever`, shutdown and close; there is no default server.
The checked-in [demo](../examples/request_demo.py) starts and stops one using a
public synthetic fixture. Never use existing GitHub/cloud credentials for this
prototype. No credential acquisition or token issuance is implemented.

## Authentication and scope

The explicit in-memory map has 1..64 opaque-token bindings. Each token is 32..256
ASCII characters using the supported `Bearer` syntax; its length is a format limit,
not a claim of entropy. `Principal` requires bounded canonical subject/team aliases
and a nonempty frozen subset of sandbox/development/test environments. No anonymous,
admin, wildcard-team or production scope exists. Configuration must come from the
trusted caller, not the resource body. Bindings are copied at construction.

The [`Bearer` header convention](https://www.rfc-editor.org/rfc/rfc6750.html#section-2.1)
is used only for opaque local matching with the stdlib comparison function. This
is not an OAuth server, JWT validator, federation integration or claim of full RFC
compliance. No TLS, issuer verification, expiry, token rotation, revocation endpoint
or secure credential store is provided. Run synthetic loopback tests only.

Exactly one Authorization header is accepted. The scheme is case-insensitive;
the opaque token is case-sensitive and separated by a single space. Credentials
are not accepted in query parameters, body fields or cookies. Unknown/missing/bad
credentials return 401 with a `Bearer` challenge, before reading the request body.
Ambiguous authorization headers return 400. A valid resource whose team or
environment is outside the principal's configured scope returns 403. Principal
subjects are trusted configuration aliases, not independently verified identities.

## Endpoint and framing

Only `POST /v1/requests` exists. The body is one resource declaration under the
existing [resource schema](../schema/README.md), not a new envelope. HTTP 200 means
`validated_only`; it neither queues nor persists a request, allocates a request ID,
checks quotas, grants approval, nor starts execution. All success/error reports
keep `admission_evaluated` and `execution_enabled` false.

The Host must be `127.0.0.1:PORT` or `localhost:PORT` matching the actual bound port.
Origin headers are rejected, no CORS headers are emitted, and queries/alternate
paths are not aliases. Each response closes its connection, forbids caching and
uses JSON with a bounded generic error code. Invalid request fields, credentials
and URLs are not echoed in diagnostics or request logs. Valid responses deliberately
include the validated synthetic declaration.

Requests need exactly one canonical decimal Content-Length and one Content-Type:
`application/json` or `application/json; charset=utf-8` (case-insensitive). Transfer-
Encoding, Expect and Content-Encoding are unsupported. Body limit is 1 MiB; JSON
keeps the existing 32-level, duplicate-member, exact-number and numeric-token
limits. Headers are checked against 8192 bytes after stdlib parsing, which also
has its own limits. I/O timeout is 2 seconds per socket operation; this is not a
whole-request deadline. The listener handles requests serially with a small socket
backlog; no throughput, availability or production hardening claim is made.

| Status | Meaning |
| --- | --- |
| 200 | Authenticated, in-scope resource passes schema; validation only |
| 400 | Ambiguous/unsupported framing, bad JSON or incomplete body |
| 401 | Missing/unsupported/unknown `Bearer` credential |
| 403 | Origin denied or resource team/environment outside configured scope |
| 404 / 405 | Unknown exact route / unsupported method |
| 408 | Socket I/O timeout |
| 411 / 413 | Missing Content-Length / body exceeds supported limit |
| 415 / 417 | Unsupported content type/encoding / expectation |
| 421 / 431 | Wrong/missing Host / headers exceed supported size |
| 422 | Readable JSON does not satisfy the resource contract |

The stdlib may reject malformed HTTP earlier; those failures use generic JSON too.
This listener must remain local and ephemeral. Production transport, admission,
durable requests, quotas, approval policy and reconciliation are outside this step.
