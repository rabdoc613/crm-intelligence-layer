"""DuckDB Connection & Schema Delegation Facade (Backward Compatible).

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import pathlib
import duckdb

from src.crm_intelligence.repository.connection import get_db_connection as _repo_get_db_connection
from src.crm_intelligence.repository.schema_manager import (
    initialize_database_schema as _repo_initialize_database_schema,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.2.0"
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
    """Initialize database schema (delegates to repository.schema_manager)."""
    sql_dir = schema_path.parent if schema_path is not None else None
    _repo_initialize_database_schema(conn=conn, sql_dir=sql_dir)


get_connection = get_db_connection
