# Validation strategy

| Area | Evidence |
| --- | --- |
| JSON decoding | Duplicate/nonfinite/malformed input, exact decimals, byte/depth/numeric limits, read-only files |
| Resource schema | Version/kind binding, missing/extra fields, all specification bounds, aliases/scopes and enums |
| Typed values | Frozen records, detached input/output, normalized round trips, direct Resource validation |
| CLI | All three valid kinds, paths with spaces, outside-root execution, 0/1/2 statuses, generic invalid diagnostics |
| Offline examples | Standalone runtime-only CLI checks, schema/typed agreement, invalid contract and input cases |

Run the commands in the root README. Tests are deterministic and use synthetic
requests, temporary files and no cloud services. Schema references are checked to
remain local. The standalone CLI checker does not need pytest or install packages.

These checks do not establish authenticated ownership, admission policy, successful
provisioning, cloud isolation, measured capacity, reconciliation or deletion.
