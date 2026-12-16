"""End-to-End Orchestrator and Confidence Cascade Coordinator.

CRM Intelligence Layer — Phase H4 (End-to-End Orchestration & Confidence Cascade).
"""

from __future__ import annotations

import logging
import time
import uuid
import duckdb

import config
from src.crm_intelligence.adjudicator import adjudicate_candidate_pair
from src.crm_intelligence.candidate_pipeline import generate_candidate_pairs
from src.crm_intelligence.context_assembler import assemble_hybrid_context
from src.crm_intelligence.db import get_db_connection
from src.crm_intelligence.errors import InvalidInputError, OrchestrationError
from src.crm_intelligence.governance_pipeline import execute_governance_pipeline
from src.crm_intelligence.schemas import (
    AdjudicationDecision,
    CandidatePair,
    PipelineRunSummary,
)
from src.crm_intelligence.vector_store import (
    initialize_vector_store,
    populate_vector_store,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.3.1"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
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


def _persist_decision(
    conn: duckdb.DuckDBPyConnection,
    decision: AdjudicationDecision,
) -> None:
    """Persist an AdjudicationDecision to DuckDB adjudication_decisions table."""
    conn.execute(
        """
        INSERT OR REPLACE INTO adjudication_decisions (
            decision_id,
            candidate_pair_id,
            source_account_id,
            target_account_id,
            decision,
            confidence,
            rationale,
            referenced_entities,
            dominant_signal,
            model_version,
            prompt_version,
            retrieval_latency_ms,
            inference_latency_ms,
            input_tokens,
            output_tokens
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            decision.decision_id,
            decision.candidate_pair_id,
            decision.source_account_id,
            decision.target_account_id,
            decision.decision,
            decision.confidence,
            decision.rationale,
            ",".join(decision.referenced_entities),
            decision.dominant_signal,
            decision.model_version,
            decision.prompt_version,
            decision.retrieval_latency_ms,
            decision.inference_latency_ms,
            decision.input_tokens,
            decision.output_tokens,
        ],
    )


def run_full_pipeline(
    duckdb_conn: duckdb.DuckDBPyConnection | None = None,
    dry_run: bool = False,
    min_score: float = 0.0,
    max_score: float = 1.0,
) -> PipelineRunSummary:
    """Orchestrate candidate discovery, confidence cascade routing, LLM adjudication, and deterministic governance."""
    start_time = time.perf_counter()
    conn = duckdb_conn or get_db_connection()

    try:
        # Step 1: Hop 1 Candidate Generation
        logger.info("Executing Hop 1 Candidate Discovery (min_score=%.2f, max_score=%.2f)...", min_score, max_score)
        candidates = generate_candidate_pairs(conn=conn, min_score=min_score, max_score=max_score)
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

        # Vector store handle for ambiguous adjudication
        collection = None

        # Step 2: Confidence Cascade Partitioning & Adjudication
        for pair in candidates:
            band = classify_confidence_band(pair.composite_score)
            logger.debug("Pair %s (score=%.4f) classified as %s", pair.pair_id, pair.composite_score, band)

            if band == "AUTO_PASS":
                auto_pass_count += 1
                decision = _create_synthetic_bypass_decision(pair, band)
            elif band == "AUTO_REJECT":
                auto_reject_count += 1
                decision = _create_synthetic_bypass_decision(pair, band)
            else:
                ambiguous_count += 1
                if collection is None and not dry_run:
                    try:
                        collection = initialize_vector_store()
                        populate_vector_store(conn, collection)
                    except Exception as exc:
                        logger.warning("Vector store init warning; proceeding with SQL facts: %s", exc)

                payload = assemble_hybrid_context(
                    duckdb_conn=conn,
                    collection=collection,
                    pair_id=pair.pair_id,
                    source_id=pair.source_account_id,
                    target_id=pair.target_account_id,
                )
                decision = adjudicate_candidate_pair(payload)

            if not dry_run:
                _persist_decision(conn, decision)

        # Step 3: Hop 3 Deterministic Governance Pipeline Execution
        committed_count = 0
        hitl_count = 0
        rejected_count = 0
        audit_written_count = 0

        gov_results = execute_governance_pipeline(duckdb_conn=conn, dry_run=dry_run)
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
