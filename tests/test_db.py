"""Unit tests for DuckDB connection management and schema initialization."""

from __future__ import annotations

import pathlib
from unittest.mock import patch
import duckdb
import pytest

from src.crm_intelligence.db import get_db_connection, init_schema
from src.crm_intelligence.errors import DatabaseError


def test_get_db_connection_memory() -> None:
    conn = get_db_connection(":memory:")
    assert conn is not None
    res = conn.execute("SELECT 1").fetchone()
    assert res == (1,)


@patch("duckdb.connect", side_effect=RuntimeError("connection fault"))
def test_get_db_connection_failure_raises(_mock_connect: patch) -> None:
    with pytest.raises(DatabaseError, match="Failed to connect to DuckDB"):
        get_db_connection(":memory:")


def test_init_schema_missing_file_raises(tmp_path: pathlib.Path) -> None:
    conn = duckdb.connect(":memory:")
    non_existent = tmp_path / "non_existent_schema.sql"
    with pytest.raises(FileNotFoundError, match="Schema file not found"):
        init_schema(conn, non_existent)


def test_init_schema_invalid_sql_raises(tmp_path: pathlib.Path) -> None:
    conn = duckdb.connect(":memory:")
    bad_schema = tmp_path / "bad_schema.sql"
    bad_schema.write_text("INVALID SQL SYNTAX HERE;", encoding="utf-8")
    with pytest.raises(DatabaseError, match="Failed to initialize schema"):
        init_schema(conn, bad_schema)


def test_init_schema_success(tmp_path: pathlib.Path) -> None:
    conn = duckdb.connect(":memory:")
    good_schema = tmp_path / "test_schema.sql"
    good_schema.write_text("CREATE TABLE test_table (id VARCHAR PRIMARY KEY);", encoding="utf-8")
    init_schema(conn, good_schema)
    assert conn.execute("SELECT count(*) FROM test_table").fetchone() == (0,)
