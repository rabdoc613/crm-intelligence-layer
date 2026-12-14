
"""Hop 2 Batch Adjudication Orchestration Pipeline.

CRM Intelligence Layer — Phase H2
"""

from __future__ import annotations

import logging
from typing import Final
import duckdb

from config import (
    ADJUDICATION_SQL_PATH,
    DUCKDB_PATH,
)
from src.crm_intelligence.adjudicator import adjudicate_candidate_pair
from src.crm_intelligence.context_assembler import assemble_hybrid_context
from src.crm_intelligence.db import get_db_connection
from src.crm_intelligence.errors import DatabaseError
from src.crm_intelligence.schemas import AdjudicationDecision
from src.crm_intelligence.vector_store import (
    initialize_vector_store,
    populate_vector_store,
)

__version__ = "1.0.0"
__canonical__ = True

logger: Final[logging.Logger] = logging.getLogger(__name__)


def execute_adjudication_pipeline(
    duckdb_conn: duckdb.DuckDBPyConnection | None = None,
    min_composite_score: float = 0.40,
    max_composite_score: float = 0.95,
) -> list[AdjudicationDecision]:
    """Execute Hop 2 adjudication over ambiguous candidate pairs in DuckDB."""
    conn = duckdb_conn or get_db_connection(DUCKDB_PATH)

    # 1. Initialize schema
    if ADJUDICATION_SQL_PATH.exists():
        schema_ddl = ADJUDICATION_SQL_PATH.read_text(encoding="utf-8")
        conn.execute(schema_ddl)

    # 2. Initialize and populate vector store
    collection = initialize_vector_store()
    try:
        populate_vector_store(conn, collection)
    except Exception as exc:
        logger.warning("Vector store population encountered error: %s", exc)

    # 3. Read ambiguous candidate pairs (0.40 < score < 0.95)
    try:
        pairs = conn.execute(
            """
            SELECT pair_id, source_account_id, target_account_id, composite_score
            FROM candidate_pairs
            WHERE composite_score > ? AND composite_score < ?
            ORDER BY composite_score DESC
            """,
            [min_composite_score, max_composite_score],
        ).fetchall()
    except Exception as exc:
        raise DatabaseError(f"Failed to query candidate_pairs: {exc}") from exc

    if not pairs:
        logger.info("Zero ambiguous candidate pairs found to adjudicate.")
        return []

    decisions: list[AdjudicationDecision] = []

    # 4. Iterate, assemble hybrid context, adjudicate and persist
    for pair_id, src_id, tgt_id, _ in pairs:
        try:
            hybrid_ctx = assemble_hybrid_context(
                duckdb_conn=conn,
                collection=collection,
                pair_id=str(pair_id),
                source_id=str(src_id),
                target_id=str(tgt_id),
            )
            decision = adjudicate_candidate_pair(hybrid_ctx)

            # Persist to DuckDB adjudication_decisions table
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
            decisions.append(decision)
        except Exception as exc:
            logger.error("Failed to adjudicate candidate pair %s: %s", pair_id, exc)

    return decisions
