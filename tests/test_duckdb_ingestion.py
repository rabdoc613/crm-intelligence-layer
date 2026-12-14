"""Unit and atomicity tests for DuckDB transactional ingestion."""

import csv
import pathlib
import pytest
import duckdb

from src.crm_intelligence.db import get_db_connection
from src.crm_intelligence.ingest import ingest_synthetic_estate
from src.crm_intelligence.errors import IngestionError, InvalidInputError
from src.crm_intelligence.generators.generate_crm_data import generate_synthetic_data


@pytest.fixture
def test_estate(tmp_path: pathlib.Path) -> tuple[duckdb.DuckDBPyConnection, pathlib.Path]:
    data_dir = tmp_path / "synthetic"
    db_file = tmp_path / "test.duckdb"
    conn = get_db_connection(db_file)
    generate_synthetic_data(num_accounts=5, seed=42)
    # Copy from generated to tmp_path
    from config import SYNTHETIC_DIR
    data_dir.mkdir(parents=True, exist_ok=True)
    for fname in ["accounts.csv", "tickets.csv", "subscriptions.csv"]:
        src = SYNTHETIC_DIR / fname
        dst = data_dir / fname
        dst.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    return conn, data_dir


def test_atomic_ingestion_success(test_estate: tuple[duckdb.DuckDBPyConnection, pathlib.Path]) -> None:
    conn, data_dir = test_estate
    counts = ingest_synthetic_estate(conn=conn, synthetic_dir=data_dir)
    assert counts["accounts"] == 5
    assert counts["tickets"] == 5
    assert counts["subscriptions"] == 5


def test_atomic_ingestion_rollback(test_estate: tuple[duckdb.DuckDBPyConnection, pathlib.Path]) -> None:
    conn, data_dir = test_estate
    subs_csv = data_dir / "subscriptions.csv"

    # Corrupt MRR column with non-integer string
    lines = subs_csv.read_text(encoding="utf-8").splitlines()
    header = lines[0]
    corrupted_row = lines[1].replace("500000", "INVALID_MRR_INT")
    subs_csv.write_text("\n".join([header, corrupted_row] + lines[2:]), encoding="utf-8")

    with pytest.raises(IngestionError):
        ingest_synthetic_estate(conn=conn, synthetic_dir=data_dir)

    # Assert complete rollback: 0 accounts committed
    acc_count = conn.execute("SELECT COUNT(*) FROM accounts;").fetchone()[0]
    assert acc_count == 0


def test_missing_csv_aborts(tmp_path: pathlib.Path) -> None:
    conn = get_db_connection(":memory:")
    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()
    with pytest.raises(FileNotFoundError):
        ingest_synthetic_estate(conn=conn, synthetic_dir=empty_dir)


def test_unknown_column_header_rejected(test_estate: tuple[duckdb.DuckDBPyConnection, pathlib.Path]) -> None:
    conn, data_dir = test_estate
    acc_csv = data_dir / "accounts.csv"
    content = acc_csv.read_text(encoding="utf-8")
    acc_csv.write_text(content.replace("account_id", "bad_header_col"), encoding="utf-8")

    with pytest.raises(InvalidInputError):
        ingest_synthetic_estate(conn=conn, synthetic_dir=data_dir)
