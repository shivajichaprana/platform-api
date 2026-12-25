# Resource contract

[resource-v1alpha1.schema.json](resource-v1alpha1.schema.json) is the Draft 2020-12
wire contract. `apiVersion` is exactly `platform.local/v1alpha1`; `kind` selects one
specification. Every field shown in the schema is required. Extra fields are
rejected at the envelope, metadata and specification levels. References stay
inside the checked-in schema; local validation does not fetch schemas.

| Metadata | Contract |
| --- | --- |
| `name`, `team` | 1..32 ASCII lowercase letters/digits, starting with a letter; single interior hyphens allowed |
| `environment` | `sandbox`, `development`, or `test` |

The reference `team/environment/kind/name` identifies a declaration in this local
model. It is not a cloud identifier, unique allocation, authenticated team claim,
or proof of ownership. Requests cannot supply approval or observed status fields.

| Kind | Specification |
| --- | --- |
| `Compute` | `size`: small/medium; `replicas`: 1..5; `imageAlias`: same alias syntax; `port`: 1024..65535 |
| `Database` | `engine`: postgresql/mysql; `size`: small/medium; `storageGiB`: 10..500 |
| `Bucket` | `access`: private; `storageGiB`: 1..1000; `retentionDays`: 1..365; `versioning`: boolean |

Image aliases describe example workloads, not registry URLs. Sizes and numeric
bounds are illustrative contract limits, not measured capacity or quota admission.
Private access and versioning are desired settings, not observed or enforced policy.
No credentials, cloud account, endpoint, external image location or executor field
is accepted. No omission triggers a default; update the full declared specification.

Numeric fields follow [JSON Schema integer semantics](https://json-schema.org/understanding-json-schema/reference/numeric):
`1.0` is integral; booleans, strings and fractional values do not satisfy integer
fields. Local decoding preserves fractional decimal values exactly, so a value
such as `2.00000000000000000001` cannot round into a valid replica count. Valid
integral values are normalized to Python integers by `parse_resource`.

## Python values and CLI

Use `api.resources.parse_resource(document)` for untrusted objects. It validates
before creating frozen `Metadata`, specification and `Resource` values. Constructing
a `Resource` directly also validates the complete serialized declaration. Individual
metadata/specification dataclasses are typed value containers; use the parser or
`Resource` to validate them. Returned dictionaries are detached copies.

From the repository root, `python -m api.resources examples/compute.json` validates
one file. Exit 0 prints the normalized declaration, reference, `valid: true` and
`execution_enabled: false`. Exit 1 prints `invalid_resource` for a readable JSON
value that fails the contract. Exit 2 emits a generic diagnostic to stderr for
unsupported input, malformed JSON or file failures, with no JSON report. Diagnostics
do not echo untrusted fields or paths. Successful reports intentionally include
the validated declaration; supply synthetic local files only.

The file reader accepts UTF-8 JSON up to 1 MiB and 32 container levels. It rejects
duplicate members, nonfinite values, numeric tokens longer than 64 characters and
absolute numeric magnitudes above 10^12. The input file is never modified.

Validation establishes only the local declaration shape and bounds. The optional
[local HTTP layer](../api/README.md) separately authenticates explicit bindings and
checks team/environment scope, then returns validation-only output. No persistent
request store, quota/approval evaluator, reconciler or infrastructure executor is
connected.
