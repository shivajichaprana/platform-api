# Resource model and declaration boundaries

The [wire contract](../schema/README.md) and checked-in JSON Schema are authoritative
for exact fields. `platform.local/v1alpha1` supports Compute, Database and Bucket.
All required fields are explicit; unknown fields are rejected. Only canonical,
bounded aliases and sandbox/development/test scopes are accepted.

| Layer | What it establishes | What it does not establish |
| --- | --- | --- |
| JSON decoder | Supported UTF-8, bounded size/depth/numbers, unique members | Authenticity or authority |
| Resource parser | Kind/specification agreement and declared bounds | Allocation, ownership or capacity |
| Local principal binding | Match to explicitly configured opaque binding | External identity, issuance, expiry or revocation |
| Team/environment check | Resource scope matches configured principal | Quota clearance or approval |
| Policy evaluation | Projected declared usage and matching local review | Live enforcement, capacity reservation or signed approval |
| Reconciliation | Drift comparison and policy-checked proposals | Real correction, observed health or convergence |

Use `parse_resource` for untrusted input. It returns frozen typed values and detached
serialized dictionaries. Direct Resource construction validates the full declaration;
individual Metadata/specification dataclasses are typed containers. Local references
are `team/environment/kind/name`, not cloud identifiers or global allocations.

[Numeric semantics and decoding limits](../schema/README.md) apply consistently to
CLI and HTTP inputs: integral values normalize, fractional decimals remain exact,
and boolean values do not count as integers. Error diagnostics omit input values;
valid reports deliberately contain the validated synthetic declaration.

## Quota and review model

The [policy contract](../policy/README.md) specifies all bounds. Rules are scoped to
one team/environment and loaded from strict JSON syntax in rules.yaml; no arbitrary
YAML tags, includes or implicit scope defaults are supported. Compute contributes
replicas; database/bucket declarations contribute storage; every declaration counts
as a resource. These units are illustrative, not measured runtime capacity or cost.

Usage must be complete, scoped and unique. Create and replace are distinct, with
reference existence checked before projection. A review is bound to the exact
resource, rules, operation and canonical usage fingerprint. Its configured reviewer
must be in scope and differ from the requester. Review cannot override a quota
breach. Reviews and completeness remain trusted caller assertions, without signatures,
time expiry, fresh inventory or a tamper-proof audit store.

## Reconciliation model

The [reconciliation contract](../reconcile/README.md) defines snapshot times, freshness
and step/catalog bounds. Missing/incomplete/future/stale snapshots suppress proposals.
Normalized desired declarations are processed in deterministic reference order.
Preceding eligible proposals affect projected usage and therefore later review
context; this projection is not reservation or a transaction. Unmanaged observed
resources remain in quota totals and are never proposed for deletion.

A declared_in_sync result means only agreement of supplied, policy-cleared
representations. The explicit synthetic replay in the demo is not an observation
of a completed correction. All reports keep execution disabled and actual
corrections at zero; no executor or cloud adapter is part of this release.
