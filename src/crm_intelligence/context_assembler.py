"""Hybrid Relational SQL and Semantic Context Assembler.

CRM Intelligence Layer — Wave 2 Remediation (SPEC-20261217-WAVE2-REV1)
"""

from __future__ import annotations

import logging
import time
from typing import Any, Final
import duckdb

from src.crm_intelligence.errors import (
    DatabaseError,
    InvalidInputError,
    VectorStoreError,
)
from src.crm_intelligence.schemas import (
    HybridContextPayload,
    StructuredAccountContext,
    TextChunk,
)
from src.crm_intelligence.vector_store import query_semantic_chunks

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.2.1"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE2-REV1"
# ─────────────────────────────────────────────────────────────

logger: Final[logging.Logger] = logging.getLogger(__name__)


def _table_columns(duckdb_conn: duckdb.DuckDBPyConnection, table: str) -> set[str]:
    """Return lowercase column names for a DuckDB table."""
    try:
        rows = duckdb_conn.execute(
            "SELECT lower(column_name) FROM information_schema.columns WHERE lower(table_name) = ?",
            [table.lower()],
        ).fetchall()
        return {str(r[0]) for r in rows}
    except Exception:
        return set()


def fetch_structured_context(
    duckdb_conn: duckdb.DuckDBPyConnection,
    account_id: str,
) -> StructuredAccountContext:
    """Retrieve deterministic relational facts for an account ID from DuckDB, projecting country defensively."""
    if duckdb_conn is None:
        raise InvalidInputError("Connection handle cannot be None.")

    if not account_id or not account_id.strip():
        raise InvalidInputError("account_id must be a non-empty string.")

    try:
        # Determine available country column defensively for DEF-004
        cols = _table_columns(duckdb_conn, "accounts")
        if "country" in cols:
            country_expr = "country"
        elif "billing_country" in cols:
            country_expr = "billing_country AS country"
        else:
            country_expr = "CAST(NULL AS VARCHAR) AS country"

        query = f"""
            SELECT 
                account_id,
                name,
                domain,
                phone,
                billing_address,
                industry,
                {country_expr},
                source_system
            FROM accounts
            WHERE account_id = ?
        """

        account_row = duckdb_conn.execute(query, [account_id]).fetchone()

        if account_row is None:
            raise InvalidInputError(f"Account ID '{account_id}' not found in database.")

        (
            acc_id,
            name,
            domain,
            phone,
            billing_address,
            industry,
            country,
            source_system,
        ) = account_row

        # 2. Support ticket count
        ticket_count_res = duckdb_conn.execute(
            "SELECT count(*) FROM tickets WHERE account_id = ?",
            [account_id],
        ).fetchone()
        ticket_count = int(ticket_count_res[0]) if ticket_count_res else 0

        # 3. Contact email domains (derived from tickets contact_email)
        contact_rows = duckdb_conn.execute(
            """
            SELECT DISTINCT split_part(contact_email, '@', 2) AS domain_part
            FROM tickets
            WHERE account_id = ?
              AND contact_email IS NOT NULL
              AND position('@' IN contact_email) > 0
            """,
            [account_id],
        ).fetchall()
        email_domains = tuple(
            sorted(row[0].strip().lower() for row in contact_rows if row[0] and row[0].strip())
        )

        # 4. Active MRR sum (converted from mrr_cents)
        mrr_res = duckdb_conn.execute(
            """
            SELECT coalesce(sum(mrr_cents), 0) / 100.0
            FROM subscriptions
            WHERE account_id = ? AND lower(status) = 'active'
            """,
            [account_id],
        ).fetchone()
        active_mrr = float(mrr_res[0]) if mrr_res and mrr_res[0] is not None else 0.0

        return StructuredAccountContext(
            account_id=str(acc_id),
            name=str(name),
            domain=str(domain) if domain else None,
            phone=str(phone) if phone else None,
            billing_address=str(billing_address) if billing_address else None,
            industry=str(industry) if industry else None,
            billing_country=str(country).strip() if country else None,
            source_system=str(source_system),
            ticket_count=ticket_count,
            contact_email_domains=email_domains,
            active_mrr_usd=active_mrr,
        )
    except InvalidInputError:
        raise
    except Exception as exc:
        raise DatabaseError(
            f"Failed to query structured context for account {account_id}: {exc}"
        ) from exc


def assemble_hybrid_context(
    duckdb_conn: duckdb.DuckDBPyConnection,
    collection: Any,
    pair_id: str,
    source_id: str,
    target_id: str,
) -> HybridContextPayload:
    """Compose structured SQL telemetry and vector-retrieved chunks for a candidate pair."""
    t0 = time.perf_counter()

    source_ctx = fetch_structured_context(duckdb_conn, source_id)
    target_ctx = fetch_structured_context(duckdb_conn, target_id)

    search_terms = [
        source_ctx.name,
        target_ctx.name,
        source_ctx.domain or "",
        target_ctx.domain or "",
    ]
    query_str = " ".join(t for t in search_terms if t)

    chunks: list[TextChunk] = []
    if collection is not None and query_str.strip():
        try:
            chunks = query_semantic_chunks(
                collection=collection,
                query_text=query_str,
                account_ids=[source_id, target_id],
                top_k=6,
            )
        except Exception as exc:
            logger.warning(
                "Semantic vector retrieval failed for pair %s; proceeding with SQL context only: %s",
                pair_id,
                exc,
            )

    latency_ms = int((time.perf_counter() - t0) * 1000)

    return HybridContextPayload(
        candidate_pair_id=pair_id,
        source_account=source_ctx,
        target_account=target_ctx,
        retrieved_chunks=tuple(chunks),
        retrieval_latency_ms=latency_ms,
    )
