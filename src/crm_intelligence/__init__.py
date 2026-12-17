"""CRM Intelligence Layer — Core Package Re-exports.

Phase H0, H1, H2, H3, H4, and Wave 3 unified package exports.
"""

from __future__ import annotations

from src.crm_intelligence.errors import (
    AdjudicationError,
    ConfigurationError,
    CrmIntelligenceError,
    DatabaseError,
    EvaluationError,
    FactualityError,
    GovernanceError,
    IngestionError,
    InvalidInputError,
    MalformedResponseError,
    OrchestrationError,
    PolicyViolationError,
    ServiceUnavailableError,
    VectorStoreError,
)
from src.crm_intelligence.schemas import (
    DECISION_JSON_SCHEMA,
    AdjudicationDecision,
    AuditLogEntry,
    CandidatePair,
    CandidateScoreBreakdown,
    EvalMetricReport,
    HitlQueueItem,
    HybridContextPayload,
    NormalizedAccount,
    OllamaModelInfo,
    OllamaTagsResponse,
    PipelineRunSummary,
    PreflightReport,
    StructuredAccountContext,
    TextChunk,
    ValidationResult,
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
from src.crm_intelligence.factuality_probe import (
    verify_entity_provenance,
)
from src.crm_intelligence.policy_gate import (
    evaluate_policy_rules,
)
from src.crm_intelligence.reversibility import (
    check_action_reversibility,
)
from src.crm_intelligence.audit_logger import (
    enqueue_hitl_ticket,
    write_audit_log_entry,
)
from src.crm_intelligence.governance_pipeline import (
    commit_governance_actions,
    evaluate_decision_gates,
    execute_governance_pipeline,
    resolve_disposition,
)
from src.crm_intelligence.orchestrator import (
    classify_confidence_band,
    run_full_pipeline,
)
from src.crm_intelligence.evaluator import (
    compute_evaluation_metrics,
    generate_retrieval_report,
    generate_tco_report,
    load_golden_set,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "2.0.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE3-REV1"
# ─────────────────────────────────────────────────────────────

__all__ = [
    # Errors
    "CrmIntelligenceError",
    "ConfigurationError",
    "DatabaseError",
    "IngestionError",
    "ServiceUnavailableError",
    "MalformedResponseError",
    "InvalidInputError",
    "VectorStoreError",
    "AdjudicationError",
    "GovernanceError",
    "FactualityError",
    "PolicyViolationError",
    "OrchestrationError",
    "EvaluationError",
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
    "ValidationResult",
    "AuditLogEntry",
    "HitlQueueItem",
    "PipelineRunSummary",
    "EvalMetricReport",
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
    # Hop 3 Governance & Validation
    "verify_entity_provenance",
    "evaluate_policy_rules",
    "check_action_reversibility",
    "write_audit_log_entry",
    "enqueue_hitl_ticket",
    "evaluate_decision_gates",
    "resolve_disposition",
    "commit_governance_actions",
    "execute_governance_pipeline",
    # Hop 4 Orchestration & Evaluation
    "classify_confidence_band",
    "run_full_pipeline",
    "load_golden_set",
    "compute_evaluation_metrics",
    "generate_tco_report",
    "generate_retrieval_report",
]
