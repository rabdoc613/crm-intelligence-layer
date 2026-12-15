"""Deterministic Entity Provenance & Factuality Probe (Gate 3b).

CRM Intelligence Layer — Phase H3.
"""

from __future__ import annotations

from typing import Sequence

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-15"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261215-H3"
# ─────────────────────────────────────────────────────────────


def verify_entity_provenance(
    referenced_entities: Sequence[str],
    valid_account_ids: set[str],
) -> tuple[bool, str | None]:
    """Assert that referenced entities in an adjudication decision strictly exist in candidate pair context.

    Args:
        referenced_entities: Collection of account ID strings referenced by the LLM.
        valid_account_ids: Set of valid account ID strings for the candidate pair.

    Returns:
        Tuple of (is_valid, failure_reason). Returns (True, None) if provenance is clean.
    """
    if not referenced_entities:
        return False, "Zero entity references provided in decision"

    if not valid_account_ids:
        return False, "Validation context missing valid account IDs"

    referenced_set = set(referenced_entities)
    invented_ids = referenced_set - valid_account_ids

    if invented_ids:
        sorted_invented = sorted(list(invented_ids))
        return False, f"Invented entity references detected: {', '.join(sorted_invented)}"

    return True, None
