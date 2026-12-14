"""CRM Intelligence Layer — Core Package Re-exports.

Phase H0, H1, and H2 unified package exports.
"""

from __future__ import annotations

from src.crm_intelligence.errors import (
    AdjudicationError,
    ConfigurationError,
    CrmIntelligenceError,
    DatabaseError,
    InvalidInputError,
    MalformedResponseError,
    ServiceUnavailableError,
    VectorStoreError,
)
from src.crm_intelligence.schemas import (
    DECISION_JSON_SCHEMA,
    AdjudicationDecision,
    CandidatePair,
    CandidateScoreBreakdown,
    HybridContextPayload,
    NormalizedAccount,
    OllamaModelInfo,
    OllamaTagsResponse,
    PreflightReport,
    StructuredAccountContext,
    TextChunk,
)
from src.crm_intelligence.vector_store import (
    chunk_text_content,
    generate_embedding,
    initialize_vector_store,
    populate_vector_store,
    query_semantic_chunks,
)
from src.crm_intelligence.context_assembler import (
    assemble_hybrid_context,
    fetch_structured_context,
)
from src.crm_intelligence.adjudicator import (
    adjudicate_candidate_pair,
    format_adjudication_prompt,
    validate_adjudication_response,
)
from src.crm_intelligence.adjudication_pipeline import (
    execute_adjudication_pipeline,
)

__version__ = "1.5.0"
__canonical__ = True

__all__ = [
    # Errors
    "CrmIntelligenceError",
    "ConfigurationError",
    "DatabaseError",
    "ServiceUnavailableError",
    "MalformedResponseError",
    "InvalidInputError",
    "VectorStoreError",
    "AdjudicationError",
    # Schemas
    "DECISION_JSON_SCHEMA",
    "OllamaModelInfo",
    "OllamaTagsResponse",
    "PreflightReport",
    "NormalizedAccount",
    "CandidateScoreBreakdown",
    "CandidatePair",
    "TextChunk",
    "StructuredAccountContext",
    "HybridContextPayload",
    "AdjudicationDecision",
    # Vector Store
    "chunk_text_content",
    "generate_embedding",
    "initialize_vector_store",
    "populate_vector_store",
    "query_semantic_chunks",
    # Context Assembly
    "fetch_structured_context",
    "assemble_hybrid_context",
    # Adjudication
    "format_adjudication_prompt",
    "validate_adjudication_response",
    "adjudicate_candidate_pair",
    "execute_adjudication_pipeline",
]