"""End-to-End Orchestrator and Confidence Cascade Coordinator.

CRM Intelligence Layer — Phase H4 (End-to-End Orchestration & Confidence Cascade).
"""

from __future__ import annotations

import logging
import time
import uuid
import duckdb

import config
from src.crm_intelligence.adjudication_pipeline import execute_adjudication_pipeline
from src.crm_intelligence.candidate_pipeline import execute_candidate_pipeline
from src.crm_intelligence.db import get_duckdb_connection
from src.crm_intelligence.errors import InvalidInputError, OrchestrationError
from src.crm_intelligence.governance_pipeline import execute_governance_pipeline
from src.crm_intelligence.schemas import (
    AdjudicationDecision,
    CandidatePair,
    PipelineRunSummary,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4"
# ─────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)


def classify_confidence_band(
    score: float,
    auto_pass_floor: float = config.AUTO_PASS_FLOOR,
    auto_reject_ceiling: float = config.AUTO_REJECT_CEILING,
) -> str:
    """Map candidate pair composite score to cascade confidence band.

    Returns:
        One of 'AUTO_PASS', 'AUTO_REJECT', or 'AMBIGUOUS'.
    """
    if not (0.0 <= score <= 1.0):
        raise InvalidInputError(f"Composite score must be bounded [0.0, 1.0], got: {score}")
    if not (0.0 <= auto_reject_ceiling < auto_pass_floor <= 1.0):
        raise InvalidInputError(
            f"Invalid cascade bounds: auto_reject_ceiling={auto_reject_ceiling} "
            f"must be less than auto_pass_floor={auto_pass_floor}"
        )

    if score >= auto_pass_floor:
        return "AUTO_PASS"
    if score <= auto_reject_ceiling:
        return "AUTO_REJECT"
    return "AMBIGUOUS"


def _create_synthetic_bypass_decision(
    pair: CandidatePair,
    band: str,
) -> AdjudicationDecision:
    """Create a synthetic deterministic AdjudicationDecision for cascade bypass pairs."""
    if band == "AUTO_PASS":
        decision_val = "MERGE"
        confidence_val = 1.0
        dominant_signal = "ein" if pair.exact_domain_match else "domain"
        rationale_text = (
            f"Deterministic cascade auto-pass: composite score {pair.composite_score:.4f} "
            f"meets or exceeds threshold {config.AUTO_PASS_FLOOR:.2f}. Hop 2 LLM bypassed."
        )
    elif band == "AUTO_REJECT":
        decision_val = "DISTINCT"
        confidence_val = 1.0
        dominant_signal = "domain"
        rationale_text = (
            f"Deterministic cascade auto-reject: composite score {pair.composite_score:.4f} "
            f"is below threshold {config.AUTO_REJECT_CEILING:.2f}. Hop 2 LLM bypassed."
        )
    else:
        raise InvalidInputError(f"Cannot generate bypass decision for band: {band}")

    return AdjudicationDecision(
        decision_id=f"DEC-BYPASS-{uuid.uuid4().hex[:12].upper()}",
        candidate_pair_id=pair.pair_id,
        source_account_id=pair.source_account_id,
        target_account_id=pair.target_account_id,
        decision=decision_val,
        confidence=confidence_val,
        rationale=rationale_text,
        referenced_entities=(pair.source_account_id, pair.target_account_id),
        dominant_signal=dominant_signal,
        model_version="cascade-bypass-v1",
        prompt_version="cascade-bypass-v1",
        retrieval_latency_ms=0,
        inference_latency_ms=0,
        input_tokens=0,
        output_tokens=0,
    )


def run_full_pipeline(
    duckdb_conn: duckdb.DuckDBPyConnection | None = None,
    dry_run: bool = False,
    min_score: float = 0.0,
    max_score: float = 1.0,
) -> PipelineRunSummary:
    """Orchestrate candidate discovery, confidence cascade routing, LLM adjudication, and deterministic governance.

    Returns:
        PipelineRunSummary dataclass instance detailing pipeline metrics.
    """
    start_time = time.perf_counter()
    conn = duckdb_conn or get_duckdb_connection()

    try:
        # Step 1: Hop 1 Candidate Ingestion, Blocking & Scoring
        logger.info("Executing Hop 1 Candidate Pipeline (min_score=%.2f, max_score=%.2f)...", min_score, max_score)
        candidates: list[CandidatePair] = execute_candidate_pipeline(
            duckdb_conn=conn,
            min_score=min_score,
            max_score=max_score,
        )
        total_discovered = len(candidates)
        logger.info("Hop 1 complete: discovered %d candidate pairs.", total_discovered)

        if total_discovered == 0:
            duration_ms = int((time.perf_counter() - start_time) * 1000)
            return PipelineRunSummary(
                total_candidates_discovered=0,
                auto_pass_bypassed=0,
                auto_reject_bypassed=0,
                ambiguous_adjudicated=0,
                total_committed=0,
                total_hitl_queued=0,
                total_rejected_validation=0,
                total_execution_ms=duration_ms,
                audit_entries_written=0,
            )

        auto_pass_count = 0
        auto_reject_count = 0
        ambiguous_count = 0
        committed_count = 0
        hitl_count = 0
        rejected_count = 0
        audit_written_count = 0

        # Step 2: Confidence Cascade Partitioning & Execution
        for pair in candidates:
            band = classify_confidence_band(pair.composite_score)
            logger.debug("Pair %s (score=%.4f) classified as %s", pair.pair_id, pair.composite_score, band)

            if band in ("AUTO_PASS", "AUTO_REJECT"):
                if band == "AUTO_PASS":
                    auto_pass_count += 1
                else:
                    auto_reject_count += 1

                decision = _create_synthetic_bypass_decision(pair, band)
                decisions_to_govern = [decision]
            else:
                ambiguous_count += 1
                # Dispatch ambiguous pair to Hop 2 LLM Adjudication
                decisions_to_govern = execute_adjudication_pipeline(
                    duckdb_conn=conn,
                    candidate_pairs=[pair],
                )

            # Step 3: Route Decisions into Hop 3 Deterministic Governance Pipeline
            for dec in decisions_to_govern:
                if dry_run:
                    # In dry-run mode, simulate without stateful DB mutation or file writes
                    logger.info("[DRY-RUN] Simulated governance for pair %s (decision=%s)", dec.candidate_pair_id, dec.decision)
                    committed_count += 1 if dec.decision == "MERGE" else 0
                else:
                    gov_results = execute_governance_pipeline(
                        duckdb_conn=conn,
                        decisions=[dec],
                    )
                    for audit_entry in gov_results:
                        audit_written_count += 1
                        if audit_entry.final_disposition == "COMMITTED":
                            committed_count += 1
                        elif audit_entry.final_disposition == "HITL_QUEUED":
                            hitl_count += 1
                        elif audit_entry.final_disposition == "REJECTED_VALIDATION":
                            rejected_count += 1

        duration_ms = int((time.perf_counter() - start_time) * 1000)
        return PipelineRunSummary(
            total_candidates_discovered=total_discovered,
            auto_pass_bypassed=auto_pass_count,
            auto_reject_bypassed=auto_reject_count,
            ambiguous_adjudicated=ambiguous_count,
            total_committed=committed_count,
            total_hitl_queued=hitl_count,
            total_rejected_validation=rejected_count,
            total_execution_ms=duration_ms,
            audit_entries_written=audit_written_count,
        )

    except Exception as exc:
        if isinstance(exc, (InvalidInputError, OrchestrationError)):
            raise
        logger.exception("Unexpected error in full pipeline orchestration: %s", exc)
        raise OrchestrationError(f"Pipeline orchestration execution failed: {exc}") from exc
