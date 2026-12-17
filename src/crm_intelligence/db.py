"""DuckDB Connection & Schema Delegation Facade (Backward Compatible).

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import pathlib
import duckdb

from config import DUCKDB_PATH, SCHEMA_SQL_PATH
from src.crm_intelligence.errors import DatabaseError
from src.crm_intelligence.repository.connection import get_db_connection as _repo_get_db_connection
from src.crm_intelligence.repository.schema_manager import (
    initialize_database_schema as _repo_initialize_database_schema,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.2.1"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE1-REV1"
# ─────────────────────────────────────────────────────────────


def get_db_connection(
    db_path: pathlib.Path | str | None = None,
    read_only: bool = False,
) -> duckdb.DuckDBPyConnection:
    """Acquire DuckDB connection (delegates to repository.connection)."""
    return _repo_get_db_connection(db_path=db_path, read_only=read_only)


def init_schema(
    conn: duckdb.DuckDBPyConnection,
    schema_path: pathlib.Path | None = None,
) -> None:
    """Execute DDL schema script or full topological schema.

    If schema_path is None, delegates to centralized repository.schema_manager.
    If schema_path is provided, executes that specific SQL file with backward-compatible error handling.

    Args:
        conn: Open DuckDB connection handle.
        schema_path: Optional explicit schema path.

    Raises:
        FileNotFoundError: If explicitly provided schema file does not exist.
        DatabaseError: If schema execution fails.
    """
    if schema_path is None:
        _repo_initialize_database_schema(conn=conn)
        return

    path = pathlib.Path(schema_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Schema file not found at: {path}")

    try:
        schema_sql = path.read_text(encoding="utf-8")
        conn.execute(schema_sql)
    except Exception as exc:
        raise DatabaseError(f"Failed to initialize schema from {path}: {exc}") from exc


get_connection = get_db_connection
