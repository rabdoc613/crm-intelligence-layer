"""Unit & Seam Tests for Vector Store & Chunking Subsystem."""

from __future__ import annotations

import pathlib
from unittest.mock import MagicMock, patch
import pytest

from src.crm_intelligence.errors import VectorStoreError
from src.crm_intelligence.vector_store import (
    chunk_text_content,
    generate_embedding,
    initialize_vector_store,
    query_semantic_chunks,
)


def test_chunk_text_content_sliding_window() -> None:
    text = "word " * 300
    chunks = chunk_text_content(text, chunk_size=100, overlap=20)
    assert len(chunks) > 1
    assert all(len(c) <= 100 for c in chunks)


def test_chunk_text_content_empty_input() -> None:
    assert chunk_text_content(None) == []
    assert chunk_text_content("") == []
    assert chunk_text_content("   ") == []


def test_chunk_text_content_invalid_bounds() -> None:
    with pytest.raises(ValueError, match="chunk_size must be positive"):
        chunk_text_content("test", chunk_size=0)
    with pytest.raises(ValueError, match="overlap must be non-negative"):
        chunk_text_content("test", chunk_size=100, overlap=100)


@patch("requests.post")
def test_generate_embedding_success(mock_post: MagicMock) -> None:
    mock_post.return_value.status_code = 200
    mock_post.return_value.json.return_value = {"embedding": [0.1, 0.2, 0.3]}
    res = generate_embedding("sample text")
    assert res == [0.1, 0.2, 0.3]


def test_initialize_vector_store_temp(tmp_path: pathlib.Path) -> None:
    coll = initialize_vector_store(persist_dir=tmp_path / "chroma", collection_name="test_coll")
    assert coll is not None
    assert coll.name == "test_coll"
