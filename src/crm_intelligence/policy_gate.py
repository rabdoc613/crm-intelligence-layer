"""Deterministic Enterprise Policy Rules Gate (Gate 3c).

CRM Intelligence Layer — Phase H3.
"""

from __future__ import annotations

from src.crm_intelligence.schemas import StructuredAccountContext

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-15"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261215-H3"
# ─────────────────────────────────────────────────────────────


def evaluate_policy_rules(
    source_ctx: StructuredAccountContext,
    target_ctx: StructuredAccountContext,
    decision: str,
    confidence: float,
    high_arr_threshold: float = 250000.0,
    confidence_floor: float = 0.70,
) -> tuple[bool, str | None]:
    """Apply deterministic enterprise business rules to an adjudication decision.

    Evaluates:
      1. High-ARR Rule: Active ARR (MRR * 12) > high_arr_threshold -> POLICY_HIGH_ARR
      2. Cross-Region Rule: Distinct billing countries -> POLICY_CROSS_REGION
      3. Explicit Uncertainty: decision == 'NEEDS_HUMAN' -> LLM_NEEDS_HUMAN
      4. Confidence Floor: decision == 'MERGE' and confidence < floor -> LOW_CONFIDENCE

    Args:
        source_ctx: Relational context of source account.
        target_ctx: Relational context of target account.
        decision: Decision string ('MERGE', 'DISTINCT', 'NEEDS_HUMAN').
        confidence: Self-reported or scored confidence in [0.0, 1.0].
        high_arr_threshold: Active ARR ceiling. Defaults to 250,000.0.
        confidence_floor: Minimum automated merge confidence. Defaults to 0.70.

    Returns:
        Tuple of (policy_passed, hitl_queue_reason). Returns (True, None) if all rules pass.
    """
    # 1. High-ARR Override Rule (MRR * 12 or active ARR)
    source_arr = source_ctx.active_mrr_usd * 12.0
    target_arr = target_ctx.active_mrr_usd * 12.0

    if source_arr > high_arr_threshold or target_arr > high_arr_threshold:
        return False, "POLICY_HIGH_ARR"

    # 2. Cross-Region Override Rule
    source_country = (source_ctx.billing_country or "").strip().upper()
    target_country = (target_ctx.billing_country or "").strip().upper()

    if source_country and target_country and source_country != target_country:
        return False, "POLICY_CROSS_REGION"

    # 3. Explicit Uncertainty Rule
    if decision == "NEEDS_HUMAN":
        return False, "LLM_NEEDS_HUMAN"

    # 4. Confidence Floor Rule (applies to MERGE)
    if decision == "MERGE" and confidence < confidence_floor:
        return False, "LOW_CONFIDENCE"

    return True, None
