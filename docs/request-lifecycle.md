# Request lifecycle and local operating guide

Run from the repository root with Python 3.10 or newer and the pinned runtime
requirements installed. Every checked-in input and identity is synthetic.

```sh
python -m api.resources examples/compute.json
python examples/request_demo.py
python examples/policy_demo.py
python examples/reconcile_demo.py
python tests/check_contracts.py
```

## Review sequence

1. Validate a declaration with the existing resource schema. CLI exit 0 prints a
   normalized declaration, 1 reports a schema failure, and 2 reports unsupported
   input or file failure. This does not submit or persist a request.
2. For the optional HTTP prototype, supply explicit in-memory authentication
   bindings to create_server. The factory binds only 127.0.0.1; there is no default
   identity, automatic listener or auth-file loader. The demo creates a transient
   synthetic listener and always stops/closes it. Never reuse real GitHub/cloud
   credentials for the prototype.
3. POST the resource itself to exact /v1/requests. The [HTTP contract](../api/README.md)
   defines Host, framing, encoding, size, timeout and status rules. Authentication
   and configured team/environment scope are distinct from policy. HTTP 200 is
   validated_only with admission_evaluated false and execution_enabled false.
4. Evaluate explicit scoped rules against declared usage. The policy helper is
   separate from HTTP; it can deny a declaration whose resource shape is valid.
   Required review must match the current resource/rules/usage/operation context.
5. Supply a scoped observed snapshot and explicit decision time to reconciliation.
   Review any proposals, denials, deferred entries and unmanaged references. No
   proposal executes. Repeated calls need caller-supplied evidence; the model
   never advances an observation clock, applies a correction or deletes resources.

## Outcomes and recovery

| Outcome | Next local action |
| --- | --- |
| Bad input/schema | Correct the synthetic declaration; do not infer acceptance |
| Scope denied | Check trusted principal configuration; body claims cannot grant access |
| Quota denied | Inspect projected usage and explicit limits; review cannot override them |
| Review required/blocked | Supply properly scoped, non-self, matching review context |
| Missing/stale/incomplete evidence | Obtain appropriate evidence independently; never replace it with a favorable projection as real observation |
| Proposed corrections | Inspect desired declarations and per-step policy; no correction has occurred |
| Deferred/unmanaged | Review the explicit remaining entries; no convergence claim |
| Declared in sync | Confirm supplied representations agree; this is not real infrastructure verification |

The [standalone contract check](../tests/check_contracts.py) verifies the same valid
resource can pass HTTP/schema checks while policy and reconciliation deny it.
It creates only a transient synthetic loopback listener, then closes it.

## Validation and release limits

Follow the [development commands](../README.md#development) and [test strategy](../tests/README.md).
CI requires the Python test matrix, static quality, runtime examples and independent
HTTP/policy authority contracts. All four aggregate results must succeed; failures,
cancellations and skips do not pass. There is no infrastructure integration test.

This is an offline/local prototype: no TLS or production server hardening, external
identity provider, secure credential store, durable request queue, verified inventory,
real approval workflow, live admission, executor or deployment is implemented.
No actual quota reservation, correction, allocation or deletion is performed.
