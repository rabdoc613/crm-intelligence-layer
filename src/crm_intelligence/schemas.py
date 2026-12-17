"""Immutable Data Envelopes and Schemas for CRM Intelligence Layer.

CRM Intelligence Layer — Reconciled Phase H0, H1, H2, H3, H4 & H5 Schemas.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final
from pydantic import BaseModel, ConfigDict, Field

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.10.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE4-REV1"
# ─────────────────────────────────────────────────────────────

# ── JSON Schema Contract for Local LLM Adjudication (IFC-001) ───────────────
DECISION_JSON_SCHEMA: Final[dict] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "properties": {
        "decision": {
            "type": "string",
            "enum": ["MERGE", "DISTINCT", "NEEDS_HUMAN"],
        },
        "confidence": {
            "type": "number",
            "minimum": 0.0,
            "maximum": 1.0,
        },
        "rationale": {
            "type": "string",
            "maxLength": 500,
        },
        "referenced_entities": {
            "type": "array",
            "items": {"type": "string"},
        },
        "dominant_signal": {
            "type": "string",
            "enum": [
                "domain",
                "name",
                "address",
                "ein",
                "ticket_overlap",
                "billing_entity",
                "context_chunks",
            ],
        },
    },
    "required": [
        "decision",
        "confidence",
        "rationale",
        "referenced_entities",
        "dominant_signal",
    ],
    "additionalProperties": False,
}


# ── Phase H0 Base Schemas & Preflight Probe ──────────────────────────────────
class OllamaModelInfo(BaseModel):
    """Pydantic model representing an individual installed model."""

    model_config = ConfigDict(frozen=True)
    name: str = Field(..., min_length=1)


class OllamaTagsResponse(BaseModel):
    """Pydantic envelope for /api/tags endpoint response."""

    model_config = ConfigDict(frozen=True)
    models: list[OllamaModelInfo] = Field(default_factory=list)


@dataclass(frozen=True)
class PreflightReport:
    """Immutable status summary emitted by preflight probe."""

    server_running: bool
    generation_model_available: bool
    embedding_model_available: bool
    missing_models: tuple[str, ...]
    discovered_models: tuple[str, ...]
    status_message: str
    execution_latency_ms: int = 0


# ── Phase H1 Blocking & Deterministic Scoring Schemas ────────────────────────
@dataclass(frozen=True)
class NormalizedAccount:
    """Immutable normalized account representation for Hop 1 blocking."""

    account_id: str
    raw_name: str
    normalized_name: str
    clean_domain: str | None = None
    phonetic_key: str | None = None
    phone_digits: str | None = None
    address_tokens: str | None = None
    source_system: str | None = None
    ein_cleaned: str | None = None
    raw_address: str | None = None
    primary_metaphone: str | None = None
    secondary_metaphone: str | None = None
    first_token_metaphone: str | None = None
    first_token_normalized: str | None = None

    @property
    def original_name(self) -> str:
        """Alias for raw_name."""
        return self.raw_name

    @property
    def cleaned_domain(self) -> str | None:
        """Alias for clean_domain."""
        return self.clean_domain


@dataclass(frozen=True)
class CandidateScoreBreakdown:
    """Immutable component-level score audit envelope."""

    domain_exact: bool = False
    domain_score: float = 0.0
    name_jaro_winkler: float = 0.0
    name_levenshtein: float = 0.0
    address_token_overlap: float = 0.0
    ein_match: bool | None = None
    phone_match: bool = False
    composite_score: float = 0.0


@dataclass(frozen=True)
class CandidatePair:
    """Immutable candidate duplicate record pair emitted by Hop 1."""

    pair_id: str
    source_account_id: str
    target_account_id: str
    block_type: str = "phonetic_domain"
    composite_score: float = 0.0
    name_similarity: float = 0.0
    address_similarity: float = 0.0
    exact_domain_match: bool = False
    exact_phone_match: bool = False
    rule_id: str = ""
    score_breakdown: CandidateScoreBreakdown | None = None


# ── Phase H2 Vector Store & Hybrid Context Schemas (IFC-001) ─────────────────
@dataclass(frozen=True)
class TextChunk:
    """Immutable data envelope representing an extracted, embedded text chunk."""

    chunk_id: str
    source_type: str  # 'ticket_body' | 'account_notes'
    source_id: str  # ticket_id or account_id
    account_id: str  # Foreign key to accounts
    chunk_index: int
    text_content: str


@dataclass(frozen=True)
class StructuredAccountContext:
    """Immutable envelope of relational account facts assembled for adjudication."""

    account_id: str
    name: str
    domain: str | None
    phone: str | None
    billing_address: str | None
    industry: str | None
    source_system: str
    ticket_count: int
    contact_email_domains: tuple[str, ...] = field(default_factory=tuple)
    active_mrr_usd: float = 0.0
    billing_country: str | None = None


@dataclass(frozen=True)
class HybridContextPayload:
    """Immutable composite container holding SQL facts and semantic chunks."""

    candidate_pair_id: str
    source_account: StructuredAccountContext
    target_account: StructuredAccountContext
    retrieved_chunks: tuple[TextChunk, ...] = field(default_factory=tuple)
    retrieval_latency_ms: int = 0


@dataclass(frozen=True)
class AdjudicationDecision:
    """Immutable record of LLM entity adjudication outcome."""

    decision_id: str
    candidate_pair_id: str
    source_account_id: str
    target_account_id: str
    decision: str  # 'MERGE' | 'DISTINCT' | 'NEEDS_HUMAN'
    confidence: float  # Bounded [0.0, 1.0]
    rationale: str
    referenced_entities: tuple[str, ...]
    dominant_signal: str
    model_version: str
    prompt_version: str
    retrieval_latency_ms: int
    inference_latency_ms: int
    input_tokens: int
    output_tokens: int


# ── Phase H3 Governance & Audit Schemas (IFC-001) ────────────────────────────
@dataclass(frozen=True)
class ValidationResult:
    """Immutable outcome envelope from the four-gate governance check."""

    schema_passed: bool
    factuality_passed: bool
    policy_passed: bool
    reversibility_passed: bool
    final_disposition: str  # 'COMMITTED' | 'HITL_QUEUED' | 'REJECTED_VALIDATION'
    hitl_queue_reason: str | None = None
    violation_details: str | None = None


@dataclass(frozen=True)
class AuditLogEntry:
    """Immutable append-only audit record tracking complete decision provenance."""

    audit_log_id: str
    timestamp: str  # UTC ISO-8601 string
    candidate_pair_id: str
    source_account_id: str
    target_account_id: str
    final_disposition: str  # 'COMMITTED' | 'HITL_QUEUED' | 'REJECTED_VALIDATION'
    action_type: str  # 'MERGE' | 'DISTINCT' | 'NO_OP'
    decision: str  # 'MERGE' | 'DISTINCT' | 'NEEDS_HUMAN'
    confidence: float
    dominant_signal: str
    hitl_queue_reason: str | None
    schema_passed: bool
    factuality_passed: bool
    policy_passed: bool
    reversibility_passed: bool
    model_version: str
    prompt_version: str
    execution_latency_ms: int = 0


@dataclass(frozen=True)
class HitlQueueItem:
    """Immutable human-in-the-loop work ticket."""

    queue_id: str
    candidate_pair_id: str
    queued_at: str  # UTC ISO-8601 string
    queue_reason: str
    source_account_id: str
    target_account_id: str
    recommended_decision: str
    confidence: float
    rationale: str


# ── Phase H4 & H5 Orchestration & Evaluation Schemas (IFC-001) ───────────────
@dataclass(frozen=True)
class PipelineRunSummary:
    """Immutable envelope summarizing an end-to-end orchestration execution."""

    total_candidates_discovered: int
    auto_pass_bypassed: int
    auto_reject_bypassed: int
    ambiguous_adjudicated: int
    total_committed: int
    total_hitl_queued: int
    total_rejected_validation: int
    total_execution_ms: int
    audit_entries_written: int


@dataclass(frozen=True)
class GoldenSetRecord:
    """Immutable ground-truth candidate record from golden dataset (Spec §3.1)."""

    candidate_pair_id: str
    source_account_id: str
    target_account_id: str
    ground_truth_decision: str  # 'MERGE' | 'DISTINCT' | 'NEEDS_HUMAN'
    ground_truth_confidence: float  # [0.0, 1.0]
    pair_difficulty: str = "MEDIUM"  # 'EASY' | 'MEDIUM' | 'HARD'
    expected_dominant_signal: str = "domain"
    rationale_note: str = ""


@dataclass(frozen=True)
class EvalMetricReport:
    """Immutable container holding golden set evaluation and calibration figures."""

    total_pairs_evaluated: int
    overall_accuracy: float  # [0.0, 1.0]
    ambiguous_band_accuracy: float | None = None  # [0.0, 1.0] or None if 0 ambiguous
    auto_pass_precision: float | None = None  # [0.0, 1.0] or None if 0 auto_pass
    auto_reject_precision: float | None = None  # [0.0, 1.0] or None if 0 auto_reject
    brier_calibration_score: float = 0.0  # Lower is better, [0.0, 1.0]
    mean_inference_latency_ms: float = 0.0
    local_tco_per_100k_usd: float = 0.0
    gpt4o_tco_per_100k_usd: float = 0.0
    claude_sonnet_tco_per_100k_usd: float = 0.0
    claude_haiku_tco_per_100k_usd: float = 0.0
    execution_mode: str = "OBSERVED"

    @property
    def total_pairs(self) -> int:
        """Alias for total_pairs_evaluated."""
        return self.total_pairs_evaluated

    @property
    def ambiguous_accuracy(self) -> float | None:
        """Alias for ambiguous_band_accuracy."""
        return self.ambiguous_band_accuracy

    @property
    def brier_score(self) -> float:
        """Alias for brier_calibration_score."""
        return self.brier_calibration_score
