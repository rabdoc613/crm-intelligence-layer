"""Vector Store Ingestion, Chunking & Semantic Search using ChromaDB.

CRM Intelligence Layer — Wave 2 Remediation (SPEC-20261217-WAVE2-REV1)
"""

from __future__ import annotations

import logging
import pathlib
import time
from typing import Any, Final, cast
import chromadb
from chromadb.config import Settings as ChromaSettings
import duckdb
import requests

from config import (
    CHROMA_COLLECTION_NAME,
    CHROMA_PERSIST_DIR,
    EMBEDDINGS_ENDPOINT,
    OLLAMA_EMBED_MODEL,
    REQUEST_TIMEOUT_SECONDS,
)
from src.crm_intelligence.errors import (
    ServiceUnavailableError,
    VectorStoreError,
)
from src.crm_intelligence.schemas import TextChunk

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.3.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE2-REV1"
# ─────────────────────────────────────────────────────────────

logger: Final[logging.Logger] = logging.getLogger(__name__)

_UPSERT_BATCH_SIZE: Final[int] = 500


def _table_columns(duckdb_conn: duckdb.DuckDBPyConnection, table: str) -> set[str]:
    """Return lowercase column names for a DuckDB table (empty set if absent)."""
    rows = duckdb_conn.execute(
        "SELECT lower(column_name) FROM information_schema.columns "
        "WHERE lower(table_name) = ?",
        [table.lower()],
    ).fetchall()
    return {str(r[0]) for r in rows}


def chunk_text_content(
    text: str | None,
    chunk_size: int = 512,
    overlap: int = 64,
) -> list[str]:
    """Slice string into overlapping character windows of bounded length."""
    if text is None:
        return []

    cleaned = text.strip()
    if not cleaned:
        return []

    if chunk_size <= 0:
        raise ValueError(f"chunk_size must be positive, got {chunk_size}")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError(
            f"overlap must be non-negative and < chunk_size ({chunk_size}), got {overlap}"
        )

    words = cleaned.split()
    if not words:
        return []

    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    step = max(1, chunk_size - overlap)
    start_idx = 0

    while start_idx < len(cleaned):
        end_idx = min(start_idx + chunk_size, len(cleaned))
        chunk = cleaned[start_idx:end_idx].strip()
        if chunk:
            chunks.append(chunk)
        if end_idx == len(cleaned):
            break
        start_idx += step

    return chunks


def generate_embedding(
    text: str,
    endpoint: str = EMBEDDINGS_ENDPOINT,
    model: str = OLLAMA_EMBED_MODEL,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> list[float]:
    """Generate dense vector embedding via local Ollama daemon with retry logic."""
    if not text.strip():
        raise VectorStoreError("Cannot generate embedding for empty text.")

    payload = {"model": model, "prompt": text}
    max_retries = 3

    for attempt in range(max_retries):
        try:
            resp = requests.post(endpoint, json=payload, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            if "embedding" not in data or not isinstance(data["embedding"], list):
                raise VectorStoreError(f"Malformed embedding response from {endpoint}")
            return [float(x) for x in data["embedding"]]
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            if attempt == max_retries - 1:
                raise ServiceUnavailableError(
                    f"Ollama embedding daemon unreachable at {endpoint} after {max_retries} attempts"
                ) from exc
            time.sleep(2**attempt)
        except requests.exceptions.HTTPError as exc:
            raise VectorStoreError(f"Ollama embedding API error: {exc}") from exc
        except Exception as exc:
            raise VectorStoreError(f"Unexpected error during embedding generation: {exc}") from exc

    raise VectorStoreError(f"Failed to generate embedding for text after {max_retries} retries")


def initialize_vector_store(
    persist_dir: pathlib.Path | str | None = None,
    collection_name: str | None = None,
) -> Any:
    """Acquire persistent ChromaDB client and retrieve or create target collection with parameterized directory support."""
    target_dir = pathlib.Path(persist_dir or CHROMA_PERSIST_DIR).resolve()
    target_coll = collection_name or CHROMA_COLLECTION_NAME

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(
            path=str(target_dir),
            settings=ChromaSettings(anonymized_telemetry=False, is_persistent=True),
        )
        collection = client.get_or_create_collection(
            name=target_coll,
            metadata={"hnsw:space": "cosine", "prototype_version": "v1.0.0"},
        )
        return collection
    except Exception as exc:
        raise VectorStoreError(
            f"Failed to initialize ChromaDB at {target_dir} for collection '{target_coll}': {exc}"
        ) from exc


def populate_vector_store(
    duckdb_conn: duckdb.DuckDBPyConnection,
    collection: Any,
) -> int:
    """Extract ticket descriptions (and account notes if present), chunk, embed, upsert."""
    try:
        ticket_rows = duckdb_conn.execute(
            """
            SELECT ticket_id, account_id, description
            FROM tickets
            WHERE description IS NOT NULL
              AND account_id IS NOT NULL
              AND length(trim(description)) > 0
            """
        ).fetchall()

        note_rows: list[tuple[Any, Any]] = []
        if "notes" in _table_columns(duckdb_conn, "accounts"):
            note_rows = duckdb_conn.execute(
                """
                SELECT account_id, notes
                FROM accounts
                WHERE notes IS NOT NULL AND length(trim(notes)) > 0
                """
            ).fetchall()
        else:
            logger.info("accounts.notes column absent; indexing ticket descriptions only.")
    except Exception as exc:
        raise VectorStoreError(f"Failed to read unstructured data from DuckDB: {exc}") from exc

    sources: list[tuple[str, str, str, str, str]] = [
        ("ticket", "ticket_body", str(tid), str(aid), str(txt))
        for tid, aid, txt in ticket_rows
    ] + [
        ("note", "account_notes", str(aid), str(aid), str(txt))
        for aid, txt in note_rows
    ]

    ids: list[str] = []
    embeddings: list[list[float]] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for prefix, source_type, source_id, account_id, text in sources:
        for idx, chunk_str in enumerate(chunk_text_content(text)):
            ids.append(f"{prefix}_{source_id}_{idx}")
            embeddings.append(generate_embedding(chunk_str))
            documents.append(chunk_str)
            metadatas.append(
                {
                    "source_type": source_type,
                    "source_id": source_id,
                    "account_id": account_id,
                    "chunk_index": idx,
                }
            )

    try:
        for start in range(0, len(ids), _UPSERT_BATCH_SIZE):
            end = start + _UPSERT_BATCH_SIZE
            collection.upsert(
                ids=ids[start:end],
                embeddings=embeddings[start:end],
                documents=documents[start:end],
                metadatas=metadatas[start:end],
            )
    except Exception as exc:
        raise VectorStoreError(f"Failed to upsert chunks into ChromaDB: {exc}") from exc

    return len(ids)


def query_semantic_chunks(
    collection: Any,
    query_text: str,
    account_ids: list[str] | tuple[str, ...],
    top_k: int = 6,
) -> list[TextChunk]:
    """Retrieve top-k semantic chunks filtered strictly by candidate account IDs."""
    if not query_text.strip() or not account_ids:
        return []

    if top_k <= 0:
        raise ValueError(f"top_k must be positive, got {top_k}")

    emb = generate_embedding(query_text)
    account_id = next(iter(account_ids))
    filter_expr = (
        {"account_id": {"$in": list(account_ids)}}
        if len(account_ids) > 1
        else {"account_id": account_id}
    )

    try:
        results = collection.query(
            query_embeddings=[emb],
            n_results=top_k,
            where=filter_expr,
        )
    except Exception as exc:
        raise VectorStoreError(f"ChromaDB semantic query execution failed: {exc}") from exc

    if not isinstance(results, dict):
        return []

    ids = cast(list[list[str]], results.get("ids") or [])
    documents = cast(list[list[str]], results.get("documents") or [])
    metadatas = cast(list[list[dict[str, Any]]], results.get("metadatas") or [])
    if not ids or not documents or not metadatas:
        return []
    if not ids[0] or not documents[0] or not metadatas[0]:
        return []

    retrieved: list[TextChunk] = []
    for chunk_id, doc, meta in zip(
        ids[0],
        documents[0],
        metadatas[0],
    ):
        retrieved.append(
            TextChunk(
                chunk_id=chunk_id,
                source_type=meta.get("source_type", "unknown"),
                source_id=meta.get("source_id", "unknown"),
                account_id=meta.get("account_id", "unknown"),
                chunk_index=int(meta.get("chunk_index", 0)),
                text_content=doc,
            )
        )

    return retrieved
