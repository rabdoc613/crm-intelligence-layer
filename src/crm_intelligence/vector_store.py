"""Vector Store Ingestion, Chunking & Semantic Search using ChromaDB.

CRM Intelligence Layer — Phase H2
"""

from __future__ import annotations

import logging
import pathlib
import time
from typing import Any, Final
import chromadb
from chromadb.config import Settings as ChromaSettings
import duckdb
import requests

from config import (
    CHROMA_COLLECTION_NAME,
    CHROMA_PERSIST_DIR,
    EMBEDDINGS_ENDPOINT,
    OLLAMA_EMBEDDING_MODEL,
    REQUEST_TIMEOUT_SECONDS,
)
from src.crm_intelligence.errors import (
    ConfigurationError,
    ServiceUnavailableError,
    VectorStoreError,
)
from src.crm_intelligence.schemas import TextChunk

__version__ = "1.0.0"
__canonical__ = True

logger: Final[logging.Logger] = logging.getLogger(__name__)


def chunk_text_content(
    text: str | None,
    chunk_size: int = 512,
    overlap: int = 64,
) -> list[str]:
    """Slice string into overlapping character windows of bounded length.

    Treats chunk_size and overlap as token/character boundaries.
    """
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

    # Approximate token-level splitting via whitespace-aware windowing
    words = cleaned.split()
    if not words:
        return []

    # If short text, return as single chunk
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
    model: str = OLLAMA_EMBEDDING_MODEL,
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
    persist_dir: pathlib.Path | None = None,
    collection_name: str | None = None,
) -> Any:
    """Acquire persistent ChromaDB client and retrieve or create target collection."""
    target_dir = persist_dir or CHROMA_PERSIST_DIR
    target_coll = collection_name or CHROMA_COLLECTION_NAME

    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        client = chromadb.PersistentClient(
            path=str(target_dir),
            settings=ChromaSettings(anonymized_telemetry=False, is_persistent=True),
        )
        collection = client.get_or_create_collection(
            name=target_coll,
            metadata={"hnsw:space": "cosine"},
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
    """Extract tickets and notes from DuckDB, chunk, embed, and upsert to ChromaDB."""
    try:
        # 1. Fetch tickets
        ticket_rows = duckdb_conn.execute(
            """
            SELECT ticket_id, account_id, body 
            FROM tickets 
            WHERE body IS NOT NULL AND length(trim(body)) > 0
            """
        ).fetchall()

        # 2. Fetch account notes
        note_rows = duckdb_conn.execute(
            """
            SELECT account_id, notes 
            FROM accounts 
            WHERE notes IS NOT NULL AND length(trim(notes)) > 0
            """
        ).fetchall()
    except Exception as exc:
        raise VectorStoreError(f"Failed to read unstructured data from DuckDB: {exc}") from exc

    total_chunks = 0
    ids: list[str] = []
    embeddings: list[list[float]] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    # Process Tickets
    for ticket_id, account_id, body in ticket_rows:
        chunks = chunk_text_content(str(body))
        for idx, chunk_str in enumerate(chunks):
            chunk_id = f"ticket_{ticket_id}_{idx}"
            emb = generate_embedding(chunk_str)
            ids.append(chunk_id)
            embeddings.append(emb)
            documents.append(chunk_str)
            metadatas.append(
                {
                    "source_type": "ticket_body",
                    "source_id": str(ticket_id),
                    "account_id": str(account_id),
                    "chunk_index": idx,
                }
            )
            total_chunks += 1

    # Process Account Notes
    for account_id, notes in note_rows:
        chunks = chunk_text_content(str(notes))
        for idx, chunk_str in enumerate(chunks):
            chunk_id = f"note_{account_id}_{idx}"
            emb = generate_embedding(chunk_str)
            ids.append(chunk_id)
            embeddings.append(emb)
            documents.append(chunk_str)
            metadatas.append(
                {
                    "source_type": "account_notes",
                    "source_id": str(account_id),
                    "account_id": str(account_id),
                    "chunk_index": idx,
                }
            )
            total_chunks += 1

    if total_chunks > 0:
        try:
            collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to upsert chunks into ChromaDB: {exc}") from exc

    return total_chunks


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
    filter_expr = (
        {"account_id": {"$in": list(account_ids)}}
        if len(account_ids) > 1
        else {"account_id": account_ids[0]}
    )

    try:
        results = collection.query(
            query_embeddings=[emb],
            n_results=top_k,
            where=filter_expr,
        )
    except Exception as exc:
        raise VectorStoreError(f"ChromaDB semantic query execution failed: {exc}") from exc

    retrieved: list[TextChunk] = []
    if not results or not results.get("ids") or not results["ids"][0]:
        return []

    for chunk_id, doc, meta in zip(
        results["ids"][0],
        results["documents"][0],
        results["metadatas"][0],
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
