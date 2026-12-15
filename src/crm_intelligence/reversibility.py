"""Single-Step Recovery & Reversibility Check (Gate 3d).

CRM Intelligence Layer — Phase H3.
"""

from __future__ import annotations

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-15"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261215-H3"
# ─────────────────────────────────────────────────────────────


def check_action_reversibility(
    source_ticket_count: int,
    target_ticket_count: int,
    decision: str,
    max_tickets: int = 100,
) -> tuple[bool, str | None]:
    """Verify if a merge operation satisfies single-step recovery thresholds.

    Args:
        source_ticket_count: Support ticket volume for source account.
        target_ticket_count: Support ticket volume for target account.
        decision: Decision string ('MERGE', 'DISTINCT', 'NEEDS_HUMAN').
        max_tickets: Maximum tickets permitted for single-step merge. Defaults to 100.

    Returns:
        Tuple of (is_reversible, failure_reason). Returns (True, None) if action is reversible.
    """
    if decision != "MERGE":
        return True, None

    if source_ticket_count > max_tickets or target_ticket_count > max_tickets:
        return False, "IRREVERSIBLE_ACTION"

    return True, None
