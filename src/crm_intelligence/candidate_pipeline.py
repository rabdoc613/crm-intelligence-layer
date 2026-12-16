"""Hop 1 Candidate Pair Generation Pipeline.

CRM Intelligence Layer — Phase H1 / Phase H4 Integration
"""

from __future__ import annotations

import logging
import uuid
import duckdb

import config
from src.crm_intelligence.blocking import (
    extract_phone_digits,
    generate_phonetic_key,
    normalize_company_name,
    normalize_domain,
)
from src.crm_intelligence.db import get_db_connection
from src.crm_intelligence.errors import DatabaseError
from src.crm_intelligence.schemas import (
    CandidatePair,
    CandidateScoreBreakdown,
    NormalizedAccount,
)
from src.crm_intelligence.scoring import (
    calculate_string_similarities,
    compute_composite_score,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.4.5"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)


def _ensure_candidate_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Ensure candidate_pairs table exists in DuckDB."""
    if config.CANDIDATE_SQL_PATH.exists():
        with open(config.CANDIDATE_SQL_PATH, "r", encoding="utf-8") as f:
            conn.execute(f.read())
    else:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS candidate_pairs (
                pair_id VARCHAR PRIMARY KEY,
                source_account_id VARCHAR NOT NULL,
                target_account_id VARCHAR NOT NULL,
                block_type VARCHAR NOT NULL,
                name_similarity DOUBLE NOT NULL,
                address_similarity DOUBLE NOT NULL,
                exact_domain_match BOOLEAN NOT NULL,
                exact_phone_match BOOLEAN NOT NULL,
                composite_score DOUBLE NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )


def generate_candidate_pairs(
    conn: duckdb.DuckDBPyConnection | None = None,
    min_score: float = config.BLOCKING_MIN_COMPOSITE_SCORE,
    max_score: float = 1.0,
) -> list[CandidatePair]:
    """Execute Hop 1 candidate discovery, blocking, scoring, and table persistence.

    Args:
        conn: Optional DuckDB connection. If None, connects to config.DUCKDB_PATH.
        min_score: Lower bound composite score threshold (defaults to config.BLOCKING_MIN_COMPOSITE_SCORE).
        max_score: Upper bound composite score threshold.

    Returns:
        List of CandidatePair records discovered.
    """
    owns_conn = False
    db_conn = conn
    if db_conn is None:
        db_conn = get_db_connection()
        owns_conn = True

    try:
        _ensure_candidate_schema(db_conn)

        # 1. Fetch raw accounts
        rows = db_conn.execute(
            """
            SELECT 
                account_id,
                name,
                domain,
                phone,
                billing_address,
                source_system
            FROM accounts
            """
        ).fetchall()

        if not rows:
            logger.info("No accounts found in database for candidate generation.")
            return []

        # 2. Normalize accounts using exact blocking.py API
        normalized: list[NormalizedAccount] = []
        for r in rows:
            acc_id, raw_name, domain, phone, addr, src_sys = r
            norm_name = normalize_company_name(raw_name)
            p_key = generate_phonetic_key(raw_name)
            p_digits = extract_phone_digits(phone) if phone else None
            clean_dom = normalize_domain(domain) if domain else None

            normalized.append(
                NormalizedAccount(
                    account_id=str(acc_id),
                    raw_name=str(raw_name),
                    normalized_name=norm_name,
                    clean_domain=clean_dom,
                    phonetic_key=p_key,
                    phone_digits=p_digits,
                    address_tokens=None,
                    source_system=str(src_sys) if src_sys else None,
                    primary_metaphone=p_key,
                )
            )

        # 3. In-memory blocking index (Domain, Phonetic, Phone)
        domain_index: dict[str, list[NormalizedAccount]] = {}
        phonetic_index: dict[str, list[NormalizedAccount]] = {}
        phone_index: dict[str, list[NormalizedAccount]] = {}

        for acc in normalized:
            if acc.clean_domain:
                domain_index.setdefault(acc.clean_domain, []).append(acc)
            if acc.phonetic_key and acc.phonetic_key != "UNKNOWN":
                phonetic_index.setdefault(acc.phonetic_key, []).append(acc)
            if acc.phone_digits:
                phone_index.setdefault(acc.phone_digits, []).append(acc)

        # 4. Form candidate pairs across partitions (strictly typed 2-tuples)
        pair_blocks: dict[tuple[str, str], set[str]] = {}

        for d_key, acc_list in domain_index.items():
            for i in range(len(acc_list)):
                for j in range(i + 1, len(acc_list)):
                    id_a = acc_list[i].account_id
                    id_b = acc_list[j].account_id
                    k: tuple[str, str] = (id_a, id_b) if id_a < id_b else (id_b, id_a)
                    pair_blocks.setdefault(k, set()).add("domain")

        for p_key, acc_list in phonetic_index.items():
            for i in range(len(acc_list)):
                for j in range(i + 1, len(acc_list)):
                    id_a = acc_list[i].account_id
                    id_b = acc_list[j].account_id
                    k = (id_a, id_b) if id_a < id_b else (id_b, id_a)
                    pair_blocks.setdefault(k, set()).add("phonetic")

        for ph_key, acc_list in phone_index.items():
            for i in range(len(acc_list)):
                for j in range(i + 1, len(acc_list)):
                    id_a = acc_list[i].account_id
                    id_b = acc_list[j].account_id
                    k = (id_a, id_b) if id_a < id_b else (id_b, id_a)
                    pair_blocks.setdefault(k, set()).add("phone")

        acc_map = {a.account_id: a for a in normalized}
        discovered_candidates: list[CandidatePair] = []

        for (src_id, tgt_id), blocks in pair_blocks.items():
            src_acc = acc_map[src_id]
            tgt_acc = acc_map[tgt_id]

            # Compute pairwise string similarities
            name_sim, lev_sim = calculate_string_similarities(
                src_acc.normalized_name, tgt_acc.normalized_name
            )

            exact_domain = bool(
                src_acc.clean_domain and src_acc.clean_domain == tgt_acc.clean_domain
            )
            exact_phone = bool(
                src_acc.phone_digits and src_acc.phone_digits == tgt_acc.phone_digits
            )

            composite = compute_composite_score(
                name_sim=name_sim,
                addr_sim=lev_sim,
                exact_domain=exact_domain,
                exact_phone=exact_phone,
            )

            if min_score <= composite <= max_score:
                pair_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{src_id}::{tgt_id}"))
                block_summary = ",".join(sorted(blocks))
                breakdown = CandidateScoreBreakdown(
                    domain_exact=exact_domain,
                    domain_score=config.EXACT_DOMAIN_BONUS if exact_domain else 0.0,
                    name_jaro_winkler=name_sim,
                    name_levenshtein=lev_sim,
                    composite_score=composite,
                )
                discovered_candidates.append(
                    CandidatePair(
                        pair_id=pair_id,
                        source_account_id=src_id,
                        target_account_id=tgt_id,
                        block_type=block_summary,
                        name_similarity=name_sim,
                        address_similarity=lev_sim,
                        exact_domain_match=exact_domain,
                        exact_phone_match=exact_phone,
                        composite_score=composite,
                        score_breakdown=breakdown,
                    )
                )

        # 5. Persist to DuckDB candidate_pairs table using ON CONFLICT update to preserve foreign keys
        with db_conn.cursor() as cur:
            cur.execute("BEGIN TRANSACTION")
            for cp in discovered_candidates:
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
                        name_similarity = EXCLUDED.name_similarity,
                        address_similarity = EXCLUDED.address_similarity,
                        exact_domain_match = EXCLUDED.exact_domain_match,
                        exact_phone_match = EXCLUDED.exact_phone_match,
                        composite_score = EXCLUDED.composite_score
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

        return discovered_candidates

    except Exception as exc:
        raise DatabaseError(f"Candidate generation pipeline failed: {exc}") from exc
    finally:
        if owns_conn:
            db_conn.close()
