"""DuckDB connection and schema management."""

from __future__ import annotations

import pathlib
import duckdb

from config import DUCKDB_PATH, SCHEMA_SQL_PATH
from src.crm_intelligence.errors import DatabaseError

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.1.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────


def get_db_connection(db_path: pathlib.Path | str | None = None) -> duckdb.DuckDBPyConnection:
    """Initialize and return a DuckDB connection."""
    target_path = str(db_path or DUCKDB_PATH)
    if target_path != ":memory:":
        pathlib.Path(target_path).parent.mkdir(parents=True, exist_ok=True)
    try:
        return duckdb.connect(target_path)
    except Exception as exc:
        raise DatabaseError(f"Failed to connect to DuckDB at {target_path}: {exc}") from exc


def init_schema(conn: duckdb.DuckDBPyConnection, schema_path: pathlib.Path | None = None) -> None:
    """Execute canonical DDL schema script."""
    path = schema_path or SCHEMA_SQL_PATH
    if not path.exists():
        raise FileNotFoundError(f"Schema file not found at: {path}")
    try:
        schema_sql = path.read_text(encoding="utf-8")
        conn.execute(schema_sql)
    except Exception as exc:
        raise DatabaseError(f"Failed to initialize schema from {path}: {exc}") from exc


get_connection = get_db_connection
