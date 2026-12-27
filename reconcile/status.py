"""Status describes caller-declared evidence and proposals, never live convergence."""

from __future__ import annotations

from collections import Counter


def summarize(
    rows: list[dict[str, object]], unmanaged: list[str], *, blocked_reason: str | None = None
) -> dict[str, object]:
    counts = dict(Counter(str(row["status"]) for row in rows))
    status = "declared_in_sync"
    if blocked_reason:
        status = "blocked"
    else:
        for candidate in ["blocked", "denied", "requires_review", "deferred", "proposed"]:
            if counts.get(candidate, 0):
                status = candidate
                break
        else:
            if unmanaged:
                status = "unmanaged_present"
    return {
        "reconciliation_status": status,
        "blocked_reason": blocked_reason,
        "counts": counts,
        "resources": rows,
        "unmanaged": unmanaged,
        "evidence_authenticated": False,
        "corrections_executed": 0,
        "admission_evaluated": False,
        "execution_enabled": False,
    }
