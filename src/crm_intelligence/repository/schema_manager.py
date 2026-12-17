"""Idempotent Topological Database Schema Manager.

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import pathlib
import duckdb

import config
from src.crm_intelligence.errors import DatabaseError, InvalidInputError

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE1-REV1"
# ─────────────────────────────────────────────────────────────

_TOPOLOGICAL_DDL_FILES: tuple[str, ...] = (
    "schema.sql",
    "candidate_schema.sql",
    "adjudication_schema.sql",
    "governance_schema.sql",
)


def initialize_database_schema(
    conn: duckdb.DuckDBPyConnection,
    sql_dir: pathlib.Path | None = None,
) -> None:
    """Execute all project DDL scripts idempotently in fixed topological sequence.

    Topological Order:
        1. schema.sql (Base accounts, tickets, subscriptions, usage_events)
        2. candidate_schema.sql (candidate_pairs table)
        3. adjudication_schema.sql (adjudication_decisions table)
        4. governance_schema.sql (governance_audit_log table & account schema updates)

    Args:
        conn: Required open DuckDB connection handle.
        sql_dir: Optional path to directory containing SQL files. Defaults to config.SQL_DIR.

    Raises:
        InvalidInputError: If conn is None.
        DatabaseError: If a DDL script is missing or fails execution.
    """
    if conn is None:
        raise InvalidInputError("Connection handle cannot be None")

    target_sql_dir = (sql_dir or config.SQL_DIR).resolve()

    for ddl_filename in _TOPOLOGICAL_DDL_FILES:
        ddl_path = target_sql_dir / ddl_filename
        if not ddl_path.exists():
            raise DatabaseError(f"Missing required DDL script at {ddl_path}")

        try:
            sql_text = ddl_path.read_text(encoding="utf-8")
            conn.execute(sql_text)
        except Exception as exc:
            raise DatabaseError(f"Failed to execute DDL script {ddl_filename}: {exc}") from exc
