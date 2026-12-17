"""DuckDB Connection Management & Read-Only Lifecycle Factory.

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import pathlib
import duckdb

import config
from src.crm_intelligence.errors import DatabaseError

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE1-REV1"
# ─────────────────────────────────────────────────────────────


def get_db_connection(
    db_path: pathlib.Path | str | None = None,
    read_only: bool = False,
) -> duckdb.DuckDBPyConnection:
    """Acquire an active DuckDB connection with strict read-only and in-memory routing.

    Args:
        db_path: Optional file path or ':memory:'. If None, defaults to config.DUCKDB_PATH.
        read_only: If True, opens connection in read-only mode, blocking DDL/DML.

    Returns:
        Active duckdb.DuckDBPyConnection handle.

    Raises:
        DatabaseError: If connection fails or read-only connection targets missing file.
    """
    try:
        if db_path == ":memory:":
            return duckdb.connect(":memory:", read_only=read_only)

        target_path = pathlib.Path(db_path or config.DUCKDB_PATH).resolve()

        if not read_only:
            target_path.parent.mkdir(parents=True, exist_ok=True)
        elif not target_path.exists():
            raise DatabaseError(f"Cannot open read-only connection to nonexistent database at {target_path}")

        return duckdb.connect(str(target_path), read_only=read_only)
    except DatabaseError:
        raise
    except Exception as exc:
        raise DatabaseError(f"Failed to connect to DuckDB at {db_path or config.DUCKDB_PATH}: {exc}") from exc
