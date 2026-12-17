"""Unit & seam tests for the vector store, chunking and embedding subsystem."""

from __future__ import annotations

import pathlib
from typing import Any
from unittest.mock import MagicMock, patch

import duckdb
import pytest
import requests

from config import CHROMA_PERSIST_DIR
from src.crm_intelligence import vector_store as vs
from src.crm_intelligence.errors import ServiceUnavailableError, VectorStoreError
from src.crm_intelligence.vector_store import (
    chunk_text_content,
    generate_embedding,
    initialize_vector_store,
    populate_vector_store,
    query_semantic_chunks,
)

FAKE_EMBEDDING = [0.1, 0.2, 0.3]


# ── chunk_text_content ───────────────────────────────────────────────────────
def test_chunk_text_content_sliding_window() -> None:
    chunks = chunk_text_content("word " * 300, chunk_size=100, overlap=20)
    assert len(chunks) > 1
    assert all(len(c) <= 100 for c in chunks)


def test_chunk_text_content_short_text_single_chunk() -> None:
    assert chunk_text_content("short note") == ["short note"]


def test_chunk_text_content_empty_input() -> None:
    assert chunk_text_content(None) == []
    assert chunk_text_content("") == []
    assert chunk_text_content("   ") == []


def test_chunk_text_content_invalid_bounds() -> None:
    with pytest.raises(ValueError, match="chunk_size must be positive"):
        chunk_text_content("test", chunk_size=0)
    with pytest.raises(ValueError, match="overlap must be non-negative"):
        chunk_text_content("test", chunk_size=100, overlap=100)


# ── generate_embedding ───────────────────────────────────────────────────────
@patch("requests.post")
def test_generate_embedding_success(mock_post: MagicMock) -> None:
    mock_post.return_value.status_code = 200
    mock_post.return_value.json.return_value = {"embedding": FAKE_EMBEDDING}
    assert generate_embedding("sample text") == FAKE_EMBEDDING


def test_generate_embedding_empty_text_raises() -> None:
    with pytest.raises(VectorStoreError, match="empty text"):
        generate_embedding("   ")


@patch("src.crm_intelligence.vector_store.time.sleep")
@patch("requests.post")
def test_generate_embedding_retry_exhaustion(
    mock_post: MagicMock, mock_sleep: MagicMock
) -> None:
    mock_post.side_effect = requests.exceptions.ConnectionError("daemon down")
    with pytest.raises(ServiceUnavailableError, match="unreachable"):
        generate_embedding("sample text")
    assert mock_post.call_count == 3
    assert mock_sleep.call_count == 2


@patch("requests.post")
def test_generate_embedding_http_error(mock_post: MagicMock) -> None:
    mock_post.return_value.raise_for_status.side_effect = requests.exceptions.HTTPError("500")
    with pytest.raises(VectorStoreError, match="API error"):
        generate_embedding("sample text")


@patch("requests.post")
def test_generate_embedding_malformed_response(mock_post: MagicMock) -> None:
    mock_post.return_value.json.return_value = {"unexpected": "shape"}
    with pytest.raises(VectorStoreError):
        generate_embedding("sample text")


# ── initialize_vector_store ──────────────────────────────────────────────────
def test_initialize_vector_store_temp(tmp_path: pathlib.Path) -> None:
    coll = initialize_vector_store(persist_dir=tmp_path / "chroma", collection_name="test_coll")
    assert coll is not None
    assert coll.name == "test_coll"


def test_initialize_vector_store_isolated_via_tmp_path(tmp_path: pathlib.Path) -> None:
    custom_dir = tmp_path / "hermetic_chroma"
    coll = initialize_vector_store(persist_dir=custom_dir, collection_name="hermetic_coll")
    assert coll.name == "hermetic_coll"
    assert custom_dir.exists()
    assert (custom_dir / "chroma.sqlite3").exists() or any(custom_dir.iterdir())


# ── populate_vector_store (real in-memory DuckDB, mocked embeddings) ─────────
@pytest.fixture
def ticket_db() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    conn.execute("CREATE TABLE accounts (account_id VARCHAR, name VARCHAR)")
    conn.execute(
        "CREATE TABLE tickets (ticket_id VARCHAR, account_id VARCHAR, description VARCHAR)"
    )
    conn.execute("INSERT INTO accounts VALUES ('A1','Acme'), ('A2','Beta')")
    conn.execute(
        "INSERT INTO tickets VALUES "
        "('T1','A1','Login failure on acme portal'),"
        "('T2','A2','Invoice question'),"
        "('T3','A2','   '),"
        "('T4',NULL,'orphan ticket without account')"
    )
    return conn


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_populate_indexes_ticket_descriptions_only(
    _mock_embed: MagicMock, ticket_db: duckdb.DuckDBPyConnection
) -> None:
    collection = MagicMock()
    total = populate_vector_store(ticket_db, collection)

    assert total == 2
    kwargs: dict[str, Any] = collection.upsert.call_args.kwargs
    assert kwargs["ids"] == ["ticket_T1_0", "ticket_T2_0"]
    assert kwargs["metadatas"][0]["account_id"] == "A1"
    assert kwargs["metadatas"][0]["source_type"] == "ticket_body"


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_populate_indexes_account_notes_when_column_present(
    _mock_embed: MagicMock, ticket_db: duckdb.DuckDBPyConnection
) -> None:
    ticket_db.execute("ALTER TABLE accounts ADD COLUMN notes VARCHAR")
    ticket_db.execute("UPDATE accounts SET notes = 'Renamed from Acme Holdings' WHERE account_id = 'A1'")
    collection = MagicMock()

    total = populate_vector_store(ticket_db, collection)

    assert total == 3
    assert "note_A1_0" in collection.upsert.call_args.kwargs["ids"]


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_populate_batches_upserts(
    _mock_embed: MagicMock,
    ticket_db: duckdb.DuckDBPyConnection,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(vs, "_UPSERT_BATCH_SIZE", 1)
    collection = MagicMock()
    assert populate_vector_store(ticket_db, collection) == 2
    assert collection.upsert.call_count == 2


def test_populate_missing_table_raises_vector_store_error() -> None:
    with pytest.raises(VectorStoreError, match="Failed to read unstructured data"):
        populate_vector_store(duckdb.connect(":memory:"), MagicMock())


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_populate_upsert_failure_raises(
    _mock_embed: MagicMock, ticket_db: duckdb.DuckDBPyConnection
) -> None:
    collection = MagicMock()
    collection.upsert.side_effect = RuntimeError("chroma down")
    with pytest.raises(VectorStoreError, match="Failed to upsert"):
        populate_vector_store(ticket_db, collection)


# ── query_semantic_chunks ────────────────────────────────────────────────────
def test_query_semantic_chunks_empty_args() -> None:
    coll = MagicMock()
    assert query_semantic_chunks(coll, "", ["A1"]) == []
    assert query_semantic_chunks(coll, "query", []) == []
    coll.query.assert_not_called()


def test_query_semantic_chunks_invalid_top_k() -> None:
    with pytest.raises(ValueError, match="top_k must be positive"):
        query_semantic_chunks(MagicMock(), "query", ["A1"], top_k=0)


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_query_semantic_chunks_maps_results_and_uses_in_filter(_mock_embed: MagicMock) -> None:
    coll = MagicMock()
    coll.query.return_value = {
        "ids": [["c1", "c2"]],
        "documents": [["doc one", "doc two"]],
        "metadatas": [
            [
                {"source_type": "ticket_body", "source_id": "T1", "account_id": "A1", "chunk_index": 0},
                {"source_type": "account_notes", "source_id": "A2", "account_id": "A2", "chunk_index": 1},
            ]
        ],
    }
    chunks = query_semantic_chunks(coll, "acme", ("A1", "A2"), top_k=2)

    assert [c.chunk_id for c in chunks] == ["c1", "c2"]
    assert chunks[1].chunk_index == 1
    assert chunks[0].text_content == "doc one"
    assert coll.query.call_args.kwargs["where"] == {"account_id": {"$in": ["A1", "A2"]}}


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_query_semantic_chunks_single_account_filter(_mock_embed: MagicMock) -> None:
    coll = MagicMock()
    coll.query.return_value = {"ids": [[]], "documents": [[]], "metadatas": [[]]}
    assert query_semantic_chunks(coll, "acme", ["A1"]) == []
    assert coll.query.call_args.kwargs["where"] == {"account_id": "A1"}


@patch.object(vs, "generate_embedding", return_value=FAKE_EMBEDDING)
def test_query_semantic_chunks_chroma_failure_raises(_mock_embed: MagicMock) -> None:
    coll = MagicMock()
    coll.query.side_effect = RuntimeError("boom")
    with pytest.raises(VectorStoreError, match="semantic query execution failed"):
        query_semantic_chunks(coll, "acme", ["A1"])
