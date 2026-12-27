# Offline reconciliation contract

`reconcile_once(desired, snapshot, principal, rules, as_of=...)` performs one bounded,
serial pass over validated declarations. It is a proposal engine, without an
executor, background scheduler, cloud adapter, persistent journal or actual drift
correction. Repeated calls with identical inputs produce the same result and do
not change any caller inputs. HTTP remains separate and validation-only.

Desired resources and snapshot resources each have at most 1000 unique references
in the principal/policy team and environment. All declarations reuse the existing
resource parser. The snapshot requires exactly team, environment, complete boolean,
observed_at and resources. Missing snapshots block; malformed or mixed-scope input
raises ValueError before any proposal is returned. Complete is a caller assertion.

Times must be valid UTC seconds in 2000..2099, spelled `YYYY-MM-DDTHH:MM:SSZ`.
A complete snapshot must not be future-dated and must be younger than the explicit
max_age_seconds (5..900, default 300); equality is stale. Incomplete/future/stale
snapshots block the entire pass with no proposals. Timestamps and observations
are not authenticated; passing these checks does not establish real freshness.

## Drift and projected policy

References include team/environment/kind/name. Absent references propose create;
same-reference changed specifications propose full replace. Normalized specification
fields are compared; names/kinds are not renamed implicitly. Observed entries absent
from desired are reported as unmanaged and retained, never proposed for deletion.

Desired references are processed in sorted order. Existing policy checks run even
for in-sync resources, so an over-quota or unreviewed declaration cannot claim a
policy-cleared state. Each eligible correction is added to a local projected usage
copy before the next policy check, preventing over-proposing the same capacity.
This deterministic ordering is not a fairness or optimization algorithm, actual
reservation, transaction or guarantee against concurrent callers.

Supplied reviews must match the exact per-step resource/rules/operation/projected
usage fingerprint. An approval for the initial snapshot is blocked if earlier
proposals changed that context. Unknown review references are rejected. The existing
reviewer scope/self-review/allowlist rules apply. Reviews remain trusted assertions,
without signatures or freshness guarantees. Quota denial always prevents a proposal.

max_steps is an integer 1..1000 (default 1000). Unprocessed desired entries are
deferred; they cannot be reported as converged. To continue, the caller supplies
new evidence explicitly; the engine never advances an observation clock itself.

## Reports and limits

Each processed reference reports drift and changed field names, policy result,
and in_sync/proposed/requires_review/denied/blocked status. Deferred entries have
no policy verdict. Proposed corrections contain the desired resource and operation;
projected_usage includes preceding proposals, not an observed post-operation state.
Unmanaged entries always remain present in the projected usage and quota totals.

Aggregate status prioritizes blocked, denied, requires_review, deferred, proposed,
then unmanaged_present. Only a fully processed policy-cleared matching desired set
with no unmanaged entries reports declared_in_sync (including an empty desired and
empty observed scope). This means agreement of supplied declarations, not actual
infrastructure convergence, health, ownership, persistence or successful correction.
An aggregate proposed status can coexist with an explicit unmanaged list.

All reports keep corrections_executed zero, evidence_authenticated false,
admission_evaluated false and execution_enabled false. The demo feeds projected
usage back as explicitly synthetic observed evidence to illustrate the comparison;
that replay is not proof that a real correction happened.
