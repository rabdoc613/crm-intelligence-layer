"""Hop 1 candidate generation pipeline and DuckDB persistence."""

from __future__ import annotations

import uuid
import duckdb
from config import BLOCKING_MIN_COMPOSITE_SCORE, CANDIDATE_SQL_PATH
from src.crm_intelligence.blocking import (
    build_blocking_index,
    extract_phone_digits,
    generate_phonetic_key,
    normalize_company_name,
    normalize_domain,
)
from src.crm_intelligence.db import get_db_connection
from src.crm_intelligence.errors import DatabaseError
from src.crm_intelligence.schemas import CandidatePair, NormalizedAccount
from src.crm_intelligence.scoring import calculate_string_similarities, compute_composite_score

__version__ = "1.0.0"
__canonical__ = True


def generate_candidate_pairs(
    conn: duckdb.DuckDBPyConnection | None = None,
    min_score: float = BLOCKING_MIN_COMPOSITE_SCORE,
) -> list[CandidatePair]:
    """Execute Hop 1 candidate generation from DuckDB and store results in candidate_pairs.

    Args:
        conn: Optional active DuckDB connection. If None, acquires canonical connection.
        min_score: Minimum composite score threshold for pair inclusion. Defaults to 0.65.

    Returns:
        List of CandidatePair records above min_score.

    Raises:
        DatabaseError: On DuckDB query or transaction failure.
    """
    owns_conn = conn is None
    db_conn = conn or get_db_connection()

    try:
        # Initialize candidate table DDL if file present
        if CANDIDATE_SQL_PATH.exists():
            db_conn.execute(CANDIDATE_SQL_PATH.read_text(encoding="utf-8"))

        # 1. Project accounts from database
        query = """
            SELECT 
                account_id,
                account_name,
                domain,
                phone,
                billing_address_1,
                billing_postal_code,
                source
            FROM accounts
            WHERE account_status = 'active' OR account_status IS NULL
        """
        rows = db_conn.execute(query).fetchall()
        if not rows:
            return []

        accounts: list[NormalizedAccount] = []
        for r in rows:
            acc_id = str(r[0])
            raw_name = str(r[1]) if r[1] is not None else ""
            raw_domain = str(r[2]) if r[2] is not None else None
            raw_phone = str(r[3]) if r[3] is not None else None
            addr_line = str(r[4]) if r[4] is not None else ""
            postal = str(r[5]) if r[5] is not None else ""
            source_sys = str(r[6]) if r[6] is not None else "unknown"

            norm_name = normalize_company_name(raw_name)
            c_domain = normalize_domain(raw_domain)
            p_digits = extract_phone_digits(raw_phone)
            ph_key = generate_phonetic_key(norm_name)
            addr_tokens = f"{addr_line.strip().lower()} {postal.strip().lower()}".strip()

            accounts.append(
                NormalizedAccount(
                    account_id=acc_id,
                    raw_name=raw_name,
                    normalized_name=norm_name,
                    clean_domain=c_domain,
                    phonetic_key=ph_key,
                    phone_digits=p_digits,
                    address_tokens=addr_tokens or None,
                    source_system=source_sys,
                )
            )

        account_map = {acc.account_id: acc for acc in accounts}

        # 2. Build multi-key inverted index
        index = build_blocking_index(accounts)

        # 3. Generate cross-product pairs within blocks (reflexive deduplication)
        pair_blocks: dict[tuple[str, str], list[str]] = {}
        for block_key, member_ids in index.items():
            sorted_members = sorted(list(member_ids))
            for i in range(len(sorted_members)):
                for j in range(i + 1, len(sorted_members)):
                    canonical_pair = (sorted_members[i], sorted_members[j])
                    pair_blocks.setdefault(canonical_pair, []).append(block_key)

        # 4. Score candidate pairs
        candidate_pairs: list[CandidatePair] = []
        for (src_id, tgt_id), blocks in pair_blocks.items():
            acc_a = account_map[src_id]
            acc_b = account_map[tgt_id]

            jw_name, _ = calculate_string_similarities(
                acc_a.normalized_name, acc_b.normalized_name
            )
            _, lev_addr = calculate_string_similarities(
                acc_a.address_tokens or "", acc_b.address_tokens or ""
            )

            exact_domain = (
                bool(acc_a.clean_domain and acc_b.clean_domain)
                and (acc_a.clean_domain == acc_b.clean_domain)
            )
            exact_phone = (
                bool(acc_a.phone_digits and acc_b.phone_digits)
                and (acc_a.phone_digits == acc_b.phone_digits)
            )

            composite = compute_composite_score(
                name_sim=jw_name,
                addr_sim=lev_addr,
                exact_domain=exact_domain,
                exact_phone=exact_phone,
            )

            if composite >= min_score:
                pair_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{src_id}::{tgt_id}"))
                block_summary = ",".join(sorted(blocks))
                candidate_pairs.append(
                    CandidatePair(
                        pair_id=pair_id,
                        source_account_id=src_id,
                        target_account_id=tgt_id,
                        block_type=block_summary,
                        name_similarity=jw_name,
                        address_similarity=lev_addr,
                        exact_domain_match=exact_domain,
                        exact_phone_match=exact_phone,
                        composite_score=composite,
                    )
                )

        # 5. Persist to DuckDB candidate_pairs table atomically
        with db_conn.cursor() as cur:
            cur.execute("BEGIN TRANSACTION")
            cur.execute("DELETE FROM candidate_pairs")
            for cp in candidate_pairs:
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

        return candidate_pairs

    except Exception as exc:
        raise DatabaseError(f"Candidate generation pipeline failed: {exc}") from exc
    finally:
        if owns_conn:
            db_conn.close()
