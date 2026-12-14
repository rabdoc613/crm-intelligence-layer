"""Data ingestion engine loading synthetic records atomically into DuckDB."""

from __future__ import annotations

import logging
import pathlib
import duckdb

from config import SYNTHETIC_DIR
from src.crm_intelligence.db import get_db_connection, init_schema
from src.crm_intelligence.errors import IngestionError, InvalidInputError

__version__ = "1.3.0"
__canonical__ = True

logger = logging.getLogger(__name__)

TABLE_FILES: dict[str, str] = {
    "accounts": "accounts.csv",
    "tickets": "tickets.csv",
    "subscriptions": "subscriptions.csv",
}


def _csv_columns(conn: duckdb.DuckDBPyConnection, escaped_path: str) -> list[str]:
    rows = conn.execute(
        f"DESCRIBE SELECT * FROM read_csv('{escaped_path}', header=true, all_varchar=true)"
    ).fetchall()
    return [r[0] for r in rows]


def ingest_synthetic_estate(
    conn: duckdb.DuckDBPyConnection | None = None,
    synthetic_dir: pathlib.Path | None = None,
) -> dict[str, int]:
    """Ingest synthetic CSV data files atomically across all tables."""
    target_dir = synthetic_dir or SYNTHETIC_DIR
    if not target_dir.exists():
        raise FileNotFoundError(f"Synthetic data directory not found: {target_dir}")

    db_conn = conn or get_db_connection()
    init_schema(db_conn)

    # 1. PRE-FLIGHT VALIDATION: Verify all files and schema headers prior to write
    table_csv_cols: dict[str, list[str]] = {}
    table_metadata: dict[str, dict[str, tuple]] = {}

    for table_name, file_name in TABLE_FILES.items():
        file_path = target_dir / file_name
        if not file_path.exists():
            raise FileNotFoundError(f"Missing required CSV for {table_name}: {file_path}")

        escaped_path = str(file_path).replace("'", "''")
        table_info = db_conn.execute(f"PRAGMA table_info('{table_name}')").fetchall()
        table_cols = {c[1]: c for c in table_info}
        csv_cols = _csv_columns(db_conn, escaped_path)

        unknown = [c for c in csv_cols if c not in table_cols]
        if unknown:
            raise InvalidInputError(f"{file_name}: unknown table columns: {unknown}")

        required = [c[1] for c in table_info if c[3] or c[5]]
        missing = [c for c in required if c not in csv_cols]
        if missing:
            raise InvalidInputError(f"{file_name}: missing required columns: {missing}")

        table_csv_cols[table_name] = csv_cols
        table_metadata[table_name] = table_cols

    # 2. ATOMIC TRANSACTIONAL LOAD
    counts: dict[str, int] = {}
    db_conn.execute("BEGIN TRANSACTION;")
    try:
        for table_name, file_name in TABLE_FILES.items():
            file_path = target_dir / file_name
            escaped_path = str(file_path).replace("'", "''")
            csv_cols = table_csv_cols[table_name]
            table_cols = table_metadata[table_name]

            col_list = ", ".join(f'"{n}"' for n in csv_cols)
            select_list = ", ".join(
                f'CAST("{n}" AS {table_cols[n][2]}) AS "{n}"' for n in csv_cols
            )

            db_conn.execute(
                f"INSERT OR REPLACE INTO {table_name} ({col_list}) "
                f"SELECT {select_list} "
                f"FROM read_csv('{escaped_path}', header=true, all_varchar=true);"
            )
            row = db_conn.execute(f"SELECT COUNT(*) FROM {table_name};").fetchone()
            counts[table_name] = int(row[0]) if row else 0

        db_conn.execute("COMMIT;")
    except Exception as exc:
        db_conn.execute("ROLLBACK;")
        raise IngestionError(f"Atomic ingestion failed across tables; transaction rolled back: {exc}") from exc

    return counts
