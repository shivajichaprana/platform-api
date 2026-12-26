# Local quota and approval contract

`load_rules(path, principal, environment)` reads `rules.yaml` using the existing
bounded JSON decoder. This file intentionally uses only strict JSON syntax;
ordinary YAML syntax, tags, includes, duplicate members and nonfinite values are
rejected. No YAML parser or new dependency is needed. All configured scopes are
validated, even those not selected. Missing teams/environments never get defaults.
Only a principal's own team and granted environment can select rules.

Rules bound resource count (1..1000), total compute replicas (0..5000), and combined
database/bucket declared storage GiB (0..1000000). Compute contributes replicas;
database and bucket contribute storage. These units are declarations, not observed
usage, bills, CPU capacity or live quota enforcement. Scope is team plus environment,
not a shared cross-environment pool. Equality is within the limit.

`evaluate_quota(resource, principal, usage, rules, operation='create')` requires a
snapshot with exactly team, environment, complete boolean and resources list.
All resources must validate, share the scope and have unique references, with at
most 1000 entries. `complete: false` blocks evaluation; absent/malformed/mixed-scope
usage fails validation. Completeness is a caller assertion, not authenticated or
fresh inventory. No observation timestamps or freshness guarantee are provided.

Create requires an absent reference. Replace requires an existing reference and
substitutes its full declaration before summing. Neither operation implicitly
deletes other resources or treats an alias change as replacement. Missing targets
or duplicate creates block. Existing over-limit usage can still deny a smaller
replacement if its projected total remains above any limit.

`evaluate_policy` additionally requires review when the kind is configured or
compute replicas are strictly above the configured threshold. `Review` binds the
exact frozen resource/rules, canonical usage fingerprint and operation. Its reviewer
must be configured, in the same team and granted environment, and different from
the requester. A mismatched review blocks; a rejection denies even when review was
optional. Quota denial cannot be overridden by review. Empty configured review
kinds are allowed; an explicit bounded reviewer list is still required.

Review principals and decisions are trusted caller assertions. This is not a
signed approval, identity-provider verification, audit store, fresh/expiring review,
or tamper-proof workflow. The caller must supply authenticated reviewer context;
request bodies do not create reviewer authority. Resource/policy/usage/operation
changes invalidate a supplied review, but unchanged evidence has no time expiry.

| policy_status | Meaning |
| --- | --- |
| eligible | Declared projection within limits; no review needed or matching approval supplied |
| requires_review | Within limits but required review missing |
| denied | Quota exceeded or matching review rejected |
| blocked | Incomplete usage, invalid create/replace context or mismatched review |

Malformed configuration/usage and scope mismatches raise ValueError, with no
positive verdict. All returned reports retain admission_evaluated and
execution_enabled false. Evaluation never reserves capacity or persists decisions;
concurrent callers can race against the same snapshot. The existing HTTP API
continues returning validated_only and does not invoke policy evaluation. There
is no executor, live enforcement, real reviewer integration or deployment.

Run `python examples/policy_demo.py` from the repository root for a synthetic
review-required database and a matching approved local result.
