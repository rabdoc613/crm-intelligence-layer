"""Candidate Pairs Persistence & Retrieval Repository Gateway.

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import duckdb

from src.crm_intelligence.errors import DatabaseError, InvalidInputError
from src.crm_intelligence.schemas import CandidatePair, CandidateScoreBreakdown

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE1-REV1"
# ─────────────────────────────────────────────────────────────


def save_candidate_pairs(
    conn: duckdb.DuckDBPyConnection,
    pairs: list[CandidatePair],
    dry_run: bool = False,
) -> int:
    """Persist candidate duplicate pairs to DuckDB with dry-run zero-mutation protection.

    Args:
        conn: Active DuckDB connection.
        pairs: List of CandidatePair domain objects to persist.
        dry_run: If True, performs zero database writes and returns 0.

    Returns:
        Integer count of records persisted (0 if dry_run=True).

    Raises:
        InvalidInputError: If conn is None.
        DatabaseError: If database transaction or execution fails.
    """
    if conn is None:
        raise InvalidInputError("Connection handle cannot be None")

    if dry_run or not pairs:
        return 0

    try:
        with conn.cursor() as cur:
            cur.execute("BEGIN TRANSACTION")
            for cp in pairs:
                cur.execute(
                    """
                    INSERT INTO candidate_pairs (
                        pair_id,
                        source_account_id,
                        target_account_id,
                        block_type,
                        name_similarity,
                        address_similarity,
                        exact_domain_match,
                        exact_phone_match,
                        composite_score
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (pair_id) DO UPDATE SET
                        block_type = EXCLUDED.block_type,
                        name_similarity = EXCLUDED.name_similarity,
                        address_similarity = EXCLUDED.address_similarity,
                        exact_domain_match = EXCLUDED.exact_domain_match,
                        exact_phone_match = EXCLUDED.exact_phone_match,
                        composite_score = EXCLUDED.composite_score;
                    """,
                    [
                        cp.pair_id,
                        cp.source_account_id,
                        cp.target_account_id,
                        cp.block_type,
                        cp.name_similarity,
                        cp.address_similarity,
                        cp.exact_domain_match,
                        cp.exact_phone_match,
                        cp.composite_score,
                    ],
                )
            cur.execute("COMMIT")
        return len(pairs)
    except Exception as exc:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise DatabaseError(f"Failed to persist candidate pairs: {exc}") from exc


def fetch_candidate_pairs(
    conn: duckdb.DuckDBPyConnection,
    min_score: float = 0.0,
    max_score: float = 1.0,
) -> list[CandidatePair]:
    """Retrieve candidate duplicate pairs within a score band ordered by score descending.

    Args:
        conn: Active DuckDB connection.
        min_score: Inclusive lower score threshold [0.0, 1.0].
        max_score: Inclusive upper score threshold [0.0, 1.0].

    Returns:
        List of CandidatePair records.

    Raises:
        InvalidInputError: If conn is None or score bounds are invalid.
        DatabaseError: If SQL query execution fails.
    """
    if conn is None:
        raise InvalidInputError("Connection handle cannot be None")

    if not (0.0 <= min_score <= max_score <= 1.0):
        raise InvalidInputError(
            f"Invalid score bounds: expected 0.0 <= min_score <= max_score <= 1.0, got min={min_score}, max={max_score}"
        )

    try:
        rows = conn.execute(
            """
            SELECT 
                pair_id,
                source_account_id,
                target_account_id,
                block_type,
                composite_score,
                name_similarity,
                address_similarity,
                exact_domain_match,
                exact_phone_match
            FROM candidate_pairs
            WHERE composite_score >= ? AND composite_score <= ?
            ORDER BY composite_score DESC;
            """,
            [min_score, max_score],
        ).fetchall()

        results: list[CandidatePair] = []
        for r in rows:
            p_id, src_id, tgt_id, b_type, comp_score, n_sim, a_sim, d_match, ph_match = r
            results.append(
                CandidatePair(
                    pair_id=str(p_id),
                    source_account_id=str(src_id),
                    target_account_id=str(tgt_id),
                    block_type=str(b_type),
                    composite_score=float(comp_score),
                    name_similarity=float(n_sim),
                    address_similarity=float(a_sim),
                    exact_domain_match=bool(d_match),
                    exact_phone_match=bool(ph_match),
                    score_breakdown=None,
                )
            )
        return results
    except InvalidInputError:
        raise
    except Exception as exc:
        raise DatabaseError(f"Failed to fetch candidate pairs from database: {exc}") from exc
