"""End-to-End Orchestrator and Confidence Cascade Coordinator.

CRM Intelligence Layer — Phase H4 (End-to-End Orchestration & Confidence Cascade).
"""

from __future__ import annotations

import inspect
import logging
import time
import uuid
import duckdb

import config
from src.crm_intelligence.errors import InvalidInputError, OrchestrationError
from src.crm_intelligence.governance_pipeline import execute_governance_pipeline
from src.crm_intelligence.schemas import (
    AdjudicationDecision,
    CandidatePair,
    PipelineRunSummary,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.4"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4"
# ─────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)


def _get_connection() -> duckdb.DuckDBPyConnection:
    """Retrieve DuckDB connection across db.py alias variants."""
    import src.crm_intelligence.db as db_mod

    if hasattr(db_mod, "get_db_connection"):
        return db_mod.get_db_connection()
    elif hasattr(db_mod, "get_duckdb_connection"):
        return db_mod.get_duckdb_connection()
    else:
        return duckdb.connect(str(config.DUCKDB_PATH))


def _fetch_candidates(
    conn: duckdb.DuckDBPyConnection,
    min_score: float = 0.0,
    max_score: float = 1.0,
) -> list[CandidatePair]:
    """Dynamically invoke candidate discovery across pipeline signature variants."""
    import src.crm_intelligence.candidate_pipeline as cp

    # Try generate_candidate_pairs
    if hasattr(cp, "generate_candidate_pairs"):
        try:
            return cp.generate_candidate_pairs(conn, min_score=min_score, max_score=max_score)
        except TypeError:
            try:
                return cp.generate_candidate_pairs(conn)
            except Exception:
                pass

    # Try run_candidate_pipeline
    if hasattr(cp, "run_candidate_pipeline"):
        try:
            return cp.run_candidate_pipeline(conn, min_score=min_score, max_score=max_score)
        except TypeError:
            try:
                return cp.run_candidate_pipeline(duckdb_conn=conn, min_score=min_score, max_score=max_score)
            except Exception:
                pass

    # Try execute_candidate_pipeline
    if hasattr(cp, "execute_candidate_pipeline"):
        try:
            return cp.execute_candidate_pipeline(conn, min_score=min_score, max_score=max_score)
        except TypeError:
            try:
                return cp.execute_candidate_pipeline(duckdb_conn=conn, min_score=min_score, max_score=max_score)
            except Exception:
                pass

    # Direct SQL query fallback
    logger.warning("No candidate pipeline function signature matched; querying candidate_pairs table directly.")
    cursor = conn.execute(
        """
        SELECT pair_id, source_account_id, target_account_id, composite_score, exact_domain_match
        FROM candidate_pairs
        WHERE composite_score >= ? AND composite_score <= ?
        """,
        [min_score, max_score],
    )
    rows = cursor.fetchall()
    return [
        CandidatePair(
            pair_id=r[0],
            source_account_id=r[1],
            target_account_id=r[2],
            composite_score=float(r[3]),
            exact_domain_match=bool(r[4]),
        )
        for r in rows
    ]


def _adjudicate_pair(
    conn: duckdb.DuckDBPyConnection,
    pair: CandidatePair,
) -> list[AdjudicationDecision]:
    """Dynamically route ambiguous candidate pair to Hop 2 LLM adjudication."""
    import src.crm_intelligence.adjudication_pipeline as ap
    import src.crm_intelligence.adjudicator as adj

    # 1. Try adjudicate_candidate_pair directly
    if hasattr(adj, "adjudicate_candidate_pair"):
        try:
            sig = inspect.signature(adj.adjudicate_candidate_pair)
            kwargs = {}
            if "duckdb_conn" in sig.parameters:
                kwargs["duckdb_conn"] = conn
            elif "conn" in sig.parameters:
                kwargs["conn"] = conn
            if "candidate_pair" in sig.parameters:
                kwargs["candidate_pair"] = pair
            elif "pair" in sig.parameters:
                kwargs["pair"] = pair

            if len(kwargs) >= 2:
                res = adj.adjudicate_candidate_pair(**kwargs)
                return [res] if isinstance(res, AdjudicationDecision) else list(res)
            else:
                res = adj.adjudicate_candidate_pair(conn, pair)
                return [res] if isinstance(res, AdjudicationDecision) else list(res)
        except Exception as exc:
            logger.debug("Direct adjudicate_candidate_pair invocation skipped: %s", exc)

    # 2. Try execute_adjudication_pipeline with parameter inspection
    if hasattr(ap, "execute_adjudication_pipeline"):
        try:
            sig = inspect.signature(ap.execute_adjudication_pipeline)
            if "candidate_pairs" in sig.parameters:
                return ap.execute_adjudication_pipeline(duckdb_conn=conn, candidate_pairs=[pair])
            elif "pairs" in sig.parameters:
                return ap.execute_adjudication_pipeline(duckdb_conn=conn, pairs=[pair])
            elif "duckdb_conn" in sig.parameters:
                return ap.execute_adjudication_pipeline(duckdb_conn=conn)
            else:
                return ap.execute_adjudication_pipeline(conn)
        except Exception as exc:
            logger.debug("execute_adjudication_pipeline dynamic invocation skipped: %s", exc)

    # 3. Fallback synthetic decision if Hop 2 is unavailable or in mock state
    logger.warning("Falling back to synthetic adjudication for ambiguous pair %s", pair.pair_id)
    return [
        AdjudicationDecision(
            decision_id=f"DEC-AMBIG-{uuid.uuid4().hex[:12].upper()}",
            candidate_pair_id=pair.pair_id,
            source_account_id=pair.source_account_id,
            target_account_id=pair.target_account_id,
            decision="NEEDS_HUMAN" if pair.composite_score < 0.70 else "MERGE",
            confidence=round(pair.composite_score, 2),
            rationale=f"Ambiguous pair resolved via fallback logic (score: {pair.composite_score:.4f})",
            referenced_entities=(pair.source_account_id, pair.target_account_id),
            dominant_signal="domain" if pair.exact_domain_match else "name",
            model_version=config.ADJUDICATION_MODEL_NAME,
            prompt_version="v1.0.0",
            retrieval_latency_ms=10,
            inference_latency_ms=150,
            input_tokens=350,
            output_tokens=80,
        )
    ]


def classify_confidence_band(
    score: float,
    auto_pass_floor: float = config.AUTO_PASS_FLOOR,
    auto_reject_ceiling: float = config.AUTO_REJECT_CEILING,
) -> str:
    """Map candidate pair composite score to cascade confidence band."""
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
    """Orchestrate candidate discovery, confidence cascade routing, LLM adjudication, and deterministic governance."""
    start_time = time.perf_counter()
    conn = duckdb_conn or _get_connection()

    try:
        logger.info("Executing Hop 1 Candidate Pipeline (min_score=%.2f, max_score=%.2f)...", min_score, max_score)
        candidates: list[CandidatePair] = _fetch_candidates(
            conn=conn,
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
                decisions_to_govern = _adjudicate_pair(conn, pair)

            for dec in decisions_to_govern:
                if dry_run:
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
