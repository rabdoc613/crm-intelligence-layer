"""Wave 1 & Wave 3 Central Repository & Persistence Unit Tests.

CRM Intelligence Layer — Wave 3 Remediation Hardening (DEF-005, W2-006)
"""

from __future__ import annotations

import pathlib
from unittest.mock import MagicMock
import pytest
import duckdb

from src.crm_intelligence.errors import DatabaseError, InvalidInputError
from src.crm_intelligence.repository.candidates import (
    fetch_candidate_pairs,
    save_candidate_pairs,
)
from src.crm_intelligence.repository.connection import get_db_connection
from src.crm_intelligence.repository.schema_manager import initialize_database_schema
from src.crm_intelligence.schemas import CandidatePair


def test_get_db_connection_in_memory() -> None:
    """Verify :memory: connection handle instantiation."""
    conn = get_db_connection(":memory:")
    assert conn is not None
    conn.execute("CREATE TABLE mem_test (id INT)")
    conn.execute("INSERT INTO mem_test VALUES (1)")
    rows = conn.execute("SELECT * FROM mem_test").fetchall()
    assert rows == [(1,)]
    conn.close()


def test_get_db_connection_read_only_blocks_mutations(tmp_path: pathlib.Path) -> None:
    """Verify read_only=True connection rejects schema creation and writes."""
    db_file = tmp_path / "readonly_test.duckdb"
    
    writer_conn = duckdb.connect(str(db_file))
    writer_conn.execute("CREATE TABLE baseline (id INT)")
    writer_conn.close()

    ro_conn = get_db_connection(db_file, read_only=True)
    with pytest.raises((duckdb.InvalidInputException, duckdb.Error, DatabaseError)):
        ro_conn.execute("CREATE TABLE write_fail (id INT)")
    ro_conn.close()


def test_get_db_connection_read_only_missing_file_raises(tmp_path: pathlib.Path) -> None:
    """Verify read_only=True on nonexistent database file raises DatabaseError."""
    missing_file = tmp_path / "nonexistent.duckdb"
    with pytest.raises(DatabaseError, match="Cannot open read-only connection to nonexistent database"):
        get_db_connection(missing_file, read_only=True)


def test_initialize_database_schema_idempotency() -> None:
    """Verify topological schema manager runs multiple times without error."""
    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)
    initialize_database_schema(conn)
    
    tables = conn.execute("SHOW TABLES").fetchall()
    table_names = {t[0] for t in tables}
    assert "accounts" in table_names
    assert "tickets" in table_names
    assert "subscriptions" in table_names
    assert "candidate_pairs" in table_names
    assert "adjudication_decisions" in table_names
    assert "governance_audit_log" in table_names
    conn.close()


def test_initialize_database_schema_null_conn_raises() -> None:
    """Verify null connection raises InvalidInputError."""
    with pytest.raises(InvalidInputError, match="Connection handle cannot be None"):
        initialize_database_schema(None)  # type: ignore[arg-type]


def test_save_candidate_pairs_writes_rows() -> None:
    """Verify candidate pair upsert persistence."""
    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)

    conn.execute(
        """
        INSERT INTO accounts (account_id, name, source_system)
        VALUES ('ACC-001', 'Alpha Corp', 'crm'), ('ACC-002', 'Beta LLC', 'crm')
        """
    )

    pair = CandidatePair(
        pair_id="P-001",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        block_type="domain",
        composite_score=0.88,
        name_similarity=0.85,
        address_similarity=0.80,
        exact_domain_match=True,
        exact_phone_match=False,
    )

    saved_count = save_candidate_pairs(conn, [pair], dry_run=False)
    assert saved_count == 1

    fetched = fetch_candidate_pairs(conn, min_score=0.80, max_score=0.90)
    assert len(fetched) == 1
    assert fetched[0].pair_id == "P-001"
    assert fetched[0].composite_score == 0.88
    conn.close()


def test_save_candidate_pairs_dry_run_zero_mutation() -> None:
    """Verify dry_run=True performs zero writes to database."""
    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)

    pair = CandidatePair(
        pair_id="P-002",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        block_type="domain",
        composite_score=0.92,
        name_similarity=0.90,
        address_similarity=0.85,
        exact_domain_match=True,
        exact_phone_match=False,
    )

    saved_count = save_candidate_pairs(conn, [pair], dry_run=True)
    assert saved_count == 0

    count = conn.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()[0]
    assert count == 0
    conn.close()


def test_save_candidate_pairs_null_conn_raises_invalid_input() -> None:
    """Verify line branch guard: save with null connection raises InvalidInputError."""
    pair = CandidatePair(
        pair_id="P-NULL",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        block_type="domain",
        composite_score=0.90,
        name_similarity=0.90,
        address_similarity=0.90,
        exact_domain_match=True,
        exact_phone_match=True,
    )
    with pytest.raises(InvalidInputError, match="Connection handle cannot be None"):
        save_candidate_pairs(None, [pair], dry_run=False)  # type: ignore[arg-type]


def test_save_candidate_pairs_empty_list_returns_zero() -> None:
    """Verify line branch guard: empty pair list returns 0 immediately."""
    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)
    assert save_candidate_pairs(conn, [], dry_run=False) == 0
    conn.close()


def test_save_candidate_pairs_rollback_on_db_error() -> None:
    """Verify error trap: SQL failure rolls back and raises DatabaseError (DEF-005, W2-006)."""
    mock_conn = MagicMock()
    mock_cursor = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_cursor.execute.side_effect = RuntimeError("Disk full / SQL syntax error")

    pair = CandidatePair(
        pair_id="P-ERR",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        block_type="domain",
        composite_score=0.90,
        name_similarity=0.90,
        address_similarity=0.90,
        exact_domain_match=True,
        exact_phone_match=True,
    )

    with pytest.raises(DatabaseError, match="Failed to persist candidate pairs"):
        save_candidate_pairs(mock_conn, [pair], dry_run=False)

    mock_conn.execute.assert_called_with("ROLLBACK")


def test_fetch_candidate_pairs_null_conn_raises_invalid_input() -> None:
    """Verify branch guard: fetch with null connection raises InvalidInputError."""
    with pytest.raises(InvalidInputError, match="Connection handle cannot be None"):
        fetch_candidate_pairs(None, min_score=0.0, max_score=1.0)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("min_score", "max_score"),
    [
        (-0.1, 0.9),
        (0.2, 1.1),
        (0.8, 0.5),
    ],
)
def test_fetch_candidate_pairs_invalid_bounds_raises_invalid_input(
    min_score: float, max_score: float
) -> None:
    """Verify branch guard: invalid min/max score bounds raise InvalidInputError."""
    conn = duckdb.connect(":memory:")
    with pytest.raises(InvalidInputError, match="Invalid score bounds"):
        fetch_candidate_pairs(conn, min_score=min_score, max_score=max_score)
    conn.close()


def test_fetch_candidate_pairs_db_error_wrapped() -> None:
    """Verify error trap: fetch failure wrapped in DatabaseError (DEF-005, W2-006)."""
    mock_conn = MagicMock()
    mock_conn.execute.side_effect = RuntimeError("Table locked")
    with pytest.raises(DatabaseError, match="Failed to fetch candidate pairs from database"):
        fetch_candidate_pairs(mock_conn, min_score=0.0, max_score=1.0)


def test_fetch_candidate_pairs_filtering() -> None:
    """Verify composite score range filtering on candidate retrieval."""
    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)

    conn.execute(
        """
        INSERT INTO accounts (account_id, name, source_system)
        VALUES ('ACC-1', 'A', 'crm'), ('ACC-2', 'B', 'crm'), ('ACC-3', 'C', 'crm')
        """
    )

    p1 = CandidatePair(
        pair_id="P-LOW",
        source_account_id="ACC-1",
        target_account_id="ACC-2",
        block_type="phonetic",
        composite_score=0.35,
        name_similarity=0.30,
        address_similarity=0.20,
        exact_domain_match=False,
        exact_phone_match=False,
    )
    p2 = CandidatePair(
        pair_id="P-HIGH",
        source_account_id="ACC-1",
        target_account_id="ACC-3",
        block_type="domain",
        composite_score=0.96,
        name_similarity=0.95,
        address_similarity=0.90,
        exact_domain_match=True,
        exact_phone_match=True,
    )

    save_candidate_pairs(conn, [p1, p2], dry_run=False)

    high_band = fetch_candidate_pairs(conn, min_score=0.95, max_score=1.0)
    assert len(high_band) == 1
    assert high_band[0].pair_id == "P-HIGH"

    low_band = fetch_candidate_pairs(conn, min_score=0.0, max_score=0.40)
    assert len(low_band) == 1
    assert low_band[0].pair_id == "P-LOW"

    conn.close()
