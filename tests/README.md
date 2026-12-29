# Validation strategy

| Area | Evidence |
| --- | --- |
| JSON decoding | Duplicate/nonfinite/malformed input, exact decimals, byte/depth/numeric limits, read-only files |
| Resource schema | Version/kind binding, missing/extra fields, all specification bounds, aliases/scopes and enums |
| Typed values | Frozen records, detached input/output, normalized round trips, direct Resource validation |
| CLI | All three valid kinds, paths with spaces, outside-root execution, 0/1/2 statuses, generic invalid diagnostics |
| Request authentication | Explicit immutable principals, copied binding maps, bounded `Bearer` syntax, no default identity |
| Request scope | Configured team/environment equality; body claims cannot grant access; schema reused |
| HTTP boundary | Auth before body reads; duplicate/framing/type/encoding/length/route/Host/Origin rejection; EOF and timeout |
| Offline examples | Runtime-only CLI and transient loopback HTTP checks, with no persistent listener |

Run the commands in the root README. Tests are deterministic and use synthetic
requests, temporary files and no cloud services. Schema references are checked to
remain local. The standalone CLI checker does not need pytest or install packages.

The HTTP prototype authenticates only its explicitly configured local bindings;
it does not establish an external identity or real ownership. These checks do not
establish admission policy, successful
provisioning, cloud isolation, measured capacity, reconciliation or deletion.

Policy regressions cover projected aggregate limits, explicit create/replace
semantics, incomplete/duplicate/mixed usage, strict rules loading and review
scope/self-review/evidence binding. Approval never overrides an exceeded quota.
The runtime-only example job also runs the synthetic policy demo. These are
caller-declared decisions, without live inventory, review authentication or admission.

Reconciliation tests cover normalized drift, missing/incomplete/future/stale
evidence, exact freshness boundaries, duplicate/mixed scope, deterministic batch
projection, in-sync policy denial, unmanaged retention, step deferral and review
binding to preceding projected proposals. The runtime-only example pipeline also
checks a proposal followed by explicitly supplied synthetic projected evidence.

Cross-layer contracts independently verify that HTTP/schema validation is not
quota clearance or reconciliation authority. Storage boundaries, incomplete usage,
review replay across changed contexts and exact freshness transitions are checked
through the same resource in each layer. `python tests/check_contracts.py` runs a
standard-library/runtime-only HTTP-to-policy-to-reconciliation check for all three
resource kinds and always closes the synthetic loopback listener.

CI has four required results: the Python 3.10/3.13 test matrix, static quality,
runtime examples and standalone HTTP/policy authority contracts. The aggregate
runs even after failed/cancelled/skipped dependencies and accepts only four success
results. The contract job installs runtime requirements only, without pytest.

Build checks exercise default/help, validation-only apply for all resource kinds,
invalid/missing inputs, executable/input paths with spaces, unchanged source files,
transient demo shutdown and nonzero tool-failure propagation through Make. The
check-target failure case uses a failing executable and never recursively runs tests.
