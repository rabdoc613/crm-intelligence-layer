"""Centralized Configuration Module with Pydantic v2 Validation.

CRM Intelligence Layer — Phase H4 (End-to-End Orchestration, Confidence Cascade & Benchmark Harness)
"""

from __future__ import annotations

import os
import pathlib
from typing import Final, Mapping
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, model_validator
from crm_error_core import ConfigurationError

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.10.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────

PROJECT_ROOT: Final[pathlib.Path] = pathlib.Path(__file__).resolve().parent

# Hop 1 feature-weight normalization tolerance (SPEC-20261216-H4-REV1 §2.1)
_WEIGHT_SUM_TOLERANCE: Final[float] = 1e-5

load_dotenv(PROJECT_ROOT / ".env")


class Settings(BaseModel):
    """Immutable environment settings definition with Pydantic v2 validation."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    # Local Ollama Daemon & Model Configuration (Canonicalized per D2)
    OLLAMA_HOST: str = Field(default="http://localhost:11434")
    OLLAMA_MODEL: str = Field(default="llama3.2:3b", min_length=1)
    OLLAMA_EMBED_MODEL: str = Field(default="nomic-embed-text", min_length=1)
    REQUEST_TIMEOUT_SECONDS: int = Field(default=120, gt=0, le=3600)

    # DuckDB Persistence (P1-4 Promotion)
    DUCKDB_PATH: pathlib.Path = Field(
        default=PROJECT_ROOT / "data" / "synthetic" / "crm_records.duckdb",
        description="DuckDB database file path for CRM records",
    )

    # Hop 1 Deterministic Blocking Parameters
    BLOCKING_MIN_COMPOSITE_SCORE: float = Field(default=0.65, ge=0.0, le=1.0)
    JARO_WINKLER_WEIGHT: float = Field(default=0.50, ge=0.0, le=1.0)
    LEVENSHTEIN_WEIGHT: float = Field(default=0.30, ge=0.0, le=1.0)
    EXACT_DOMAIN_BONUS: float = Field(default=0.20, ge=0.0, le=1.0)

    # Hop 2 Vector Store (ChromaDB) Configuration
    CHROMA_PERSIST_DIR: pathlib.Path = Field(
        default=PROJECT_ROOT / "data" / "chroma_db",
        description="Persistent directory path for ChromaDB vector storage",
    )
    CHROMA_COLLECTION_NAME: str = Field(
        default="crm_unstructured_v1",
        description="ChromaDB collection identifier for CRM text embeddings",
    )
    EMBEDDING_MODEL_NAME: str = Field(
        default="nomic-embed-text",
        description="Ollama embedding model name alias",
    )

    # Hop 2 Local LLM Adjudication Parameters
    ADJUDICATION_MODEL_NAME: str = Field(
        default="llama3.2:3b",
        description="Primary Ollama model for LLM duplicate adjudication alias",
    )
    ADJUDICATION_TEMPERATURE: float = Field(
        default=0.1,
        ge=0.0,
        le=1.0,
        description="Inference temperature for deterministic LLM adjudication",
    )
    ADJUDICATION_TOP_P: float = Field(
        default=0.9,
        ge=0.0,
        le=1.0,
        description="Top-p sampling parameter for adjudication",
    )
    ADJUDICATION_MAX_TOKENS: int = Field(
        default=400,
        ge=50,
        le=2048,
        description="Max tokens generated for structured adjudication JSON",
    )
    ADJUDICATION_SEED: int = Field(
        default=42,
        description="Random seed for deterministic LLM reproducibility",
    )

    # Hop 3 Deterministic Governance Policy Parameters
    POLICY_HIGH_ARR_THRESHOLD_USD: float = Field(
        default=250000.0,
        ge=0.0,
        description="Active ARR ceiling above which decisions automatically route to HITL queue",
    )
    POLICY_CONFIDENCE_FLOOR: float = Field(
        default=0.70,
        ge=0.0,
        le=1.0,
        description="Minimum LLM confidence required for automated write without HITL review",
    )
    REVERSIBILITY_MAX_TICKETS: int = Field(
        default=100,
        ge=0,
        description="Maximum support ticket count allowed for single-step automated merge",
    )
    AUDIT_DIR: pathlib.Path = Field(
        default=PROJECT_ROOT / "audit",
        description="Directory path for append-only audit logs",
    )
    HITL_DIR: pathlib.Path = Field(
        default=PROJECT_ROOT / "hitl",
        description="Directory path for pending human review queue JSONL files",
    )

    # Hop 4 Confidence Cascade Routing Parameters
    AUTO_PASS_FLOOR: float = Field(
        default=0.95,
        ge=0.0,
        le=1.0,
        description="Deterministic score floor for Hop 2 LLM bypass (automatic merge)",
    )
    AUTO_REJECT_CEILING: float = Field(
        default=0.40,
        ge=0.0,
        le=1.0,
        description="Deterministic score ceiling for Hop 2 LLM bypass (automatic distinct)",
    )

    # Hop 4 Benchmark Evaluation & TCO Pricing Baselines
    EVAL_DIR: pathlib.Path = Field(
        default=PROJECT_ROOT / "eval",
        description="Directory path for golden sets and evaluation reports",
    )
    GPT4O_INPUT_COST_PER_M: float = Field(default=2.50, ge=0.0)
    GPT4O_OUTPUT_COST_PER_M: float = Field(default=10.00, ge=0.0)
    CLAUDE_SONNET_INPUT_COST_PER_M: float = Field(default=3.00, ge=0.0)
    CLAUDE_SONNET_OUTPUT_COST_PER_M: float = Field(default=15.00, ge=0.0)
    CLAUDE_HAIKU_INPUT_COST_PER_M: float = Field(default=0.80, ge=0.0)
    CLAUDE_HAIKU_OUTPUT_COST_PER_M: float = Field(default=4.00, ge=0.0)
    LOCAL_POWER_DRAW_WATTS: float = Field(default=45.0, ge=0.0)
    LOCAL_ELECTRICITY_COST_KWH: float = Field(default=0.15, ge=0.0)

    @model_validator(mode="after")
    def validate_cascade_and_weights(self) -> Settings:
        """Enforce cascade ordering, blocking consistency, and normalized weights."""
        # 1. Cascade threshold invariant: 0.0 <= AUTO_REJECT_CEILING < AUTO_PASS_FLOOR <= 1.0
        if self.AUTO_REJECT_CEILING >= self.AUTO_PASS_FLOOR:
            raise ValueError(
                f"AUTO_REJECT_CEILING ({self.AUTO_REJECT_CEILING}) must be strictly less than "
                f"AUTO_PASS_FLOOR ({self.AUTO_PASS_FLOOR})"
            )

        # 2. Blocking vs auto-reject invariant: BLOCKING_MIN_COMPOSITE_SCORE >= AUTO_REJECT_CEILING
        if self.BLOCKING_MIN_COMPOSITE_SCORE < self.AUTO_REJECT_CEILING:
            raise ValueError(
                f"BLOCKING_MIN_COMPOSITE_SCORE ({self.BLOCKING_MIN_COMPOSITE_SCORE}) must be >= "
                f"AUTO_REJECT_CEILING ({self.AUTO_REJECT_CEILING})"
            )

        # 3. Normalized feature weights invariant (sum == 1.0 within tolerance)
        weights_sum = self.JARO_WINKLER_WEIGHT + self.LEVENSHTEIN_WEIGHT + self.EXACT_DOMAIN_BONUS
        if abs(weights_sum - 1.0) > _WEIGHT_SUM_TOLERANCE:
            raise ValueError(f"Hop 1 feature weights must sum to 1.0 (got {weights_sum:.4f})")

        return self


def load_settings(env_override: Mapping[str, str] | None = None) -> Settings:
    """Load and validate settings from environment or explicit dictionary."""
    env_source = os.environ if env_override is None else env_override
    try:
        settings_obj = Settings.model_validate(dict(env_source))
        host = settings_obj.OLLAMA_HOST.lower()
        if not (host.startswith("http://") or host.startswith("https://")):
            raise ValueError(f"OLLAMA_HOST must use http:// or https:// scheme, got: {host}")
        return settings_obj
    except Exception as exc:
        raise ConfigurationError(f"Invalid configuration: {exc}") from exc


_SETTINGS: Final[Settings] = load_settings()

# Base Ollama URLs & Endpoints
OLLAMA_BASE_URL: Final[str] = _SETTINGS.OLLAMA_HOST.rstrip("/")
TAGS_ENDPOINT: Final[str] = f"{OLLAMA_BASE_URL}/api/tags"
GENERATE_ENDPOINT: Final[str] = f"{OLLAMA_BASE_URL}/api/generate"
EMBEDDINGS_ENDPOINT: Final[str] = f"{OLLAMA_BASE_URL}/api/embeddings"

# Canonical Model Designations (D2)
OLLAMA_MODEL: Final[str] = _SETTINGS.OLLAMA_MODEL
OLLAMA_EMBED_MODEL: Final[str] = _SETTINGS.OLLAMA_EMBED_MODEL

# Backwards-Compatible Model Aliases
OLLAMA_GENERATION_MODEL: Final[str] = _SETTINGS.OLLAMA_MODEL
OLLAMA_EMBEDDING_MODEL: Final[str] = _SETTINGS.OLLAMA_EMBED_MODEL
ADJUDICATION_MODEL_NAME: Final[str] = _SETTINGS.ADJUDICATION_MODEL_NAME
EMBEDDING_MODEL_NAME: Final[str] = _SETTINGS.EMBEDDING_MODEL_NAME
REQUEST_TIMEOUT_SECONDS: Final[int] = _SETTINGS.REQUEST_TIMEOUT_SECONDS

# Hop 1 Scoring Weights
BLOCKING_MIN_COMPOSITE_SCORE: Final[float] = _SETTINGS.BLOCKING_MIN_COMPOSITE_SCORE
JARO_WINKLER_WEIGHT: Final[float] = _SETTINGS.JARO_WINKLER_WEIGHT
LEVENSHTEIN_WEIGHT: Final[float] = _SETTINGS.LEVENSHTEIN_WEIGHT
EXACT_DOMAIN_BONUS: Final[float] = _SETTINGS.EXACT_DOMAIN_BONUS

# Hop 2 Vector & LLM Constants
CHROMA_PERSIST_DIR: Final[pathlib.Path] = _SETTINGS.CHROMA_PERSIST_DIR
CHROMA_COLLECTION_NAME: Final[str] = _SETTINGS.CHROMA_COLLECTION_NAME
ADJUDICATION_TEMPERATURE: Final[float] = _SETTINGS.ADJUDICATION_TEMPERATURE
ADJUDICATION_TOP_P: Final[float] = _SETTINGS.ADJUDICATION_TOP_P
ADJUDICATION_MAX_TOKENS: Final[int] = _SETTINGS.ADJUDICATION_MAX_TOKENS
ADJUDICATION_SEED: Final[int] = _SETTINGS.ADJUDICATION_SEED

# Hop 3 Deterministic Governance Thresholds & Directories
POLICY_HIGH_ARR_THRESHOLD_USD: Final[float] = _SETTINGS.POLICY_HIGH_ARR_THRESHOLD_USD
POLICY_CONFIDENCE_FLOOR: Final[float] = _SETTINGS.POLICY_CONFIDENCE_FLOOR
REVERSIBILITY_MAX_TICKETS: Final[int] = _SETTINGS.REVERSIBILITY_MAX_TICKETS
AUDIT_DIR: Final[pathlib.Path] = _SETTINGS.AUDIT_DIR
HITL_DIR: Final[pathlib.Path] = _SETTINGS.HITL_DIR
AUDIT_LOG_PATH: Final[pathlib.Path] = AUDIT_DIR / "crm_intelligence_audit.jsonl"
HITL_QUEUE_PATH: Final[pathlib.Path] = HITL_DIR / "pending_queue.jsonl"

# Hop 4 Confidence Cascade Thresholds & Benchmark Paths
AUTO_PASS_FLOOR: Final[float] = _SETTINGS.AUTO_PASS_FLOOR
AUTO_REJECT_CEILING: Final[float] = _SETTINGS.AUTO_REJECT_CEILING
EVAL_DIR: Final[pathlib.Path] = _SETTINGS.EVAL_DIR
GOLDEN_SET_PATH: Final[pathlib.Path] = EVAL_DIR / "golden_set_v1.jsonl"
TCO_REPORT_PATH: Final[pathlib.Path] = EVAL_DIR / "tco_comparison_v1.md"
RETRIEVAL_REPORT_PATH: Final[pathlib.Path] = EVAL_DIR / "retrieval_comparison_v1.md"

# Cloud Pricing Baselines & Local Electricity Defaults
GPT4O_INPUT_COST_PER_M: Final[float] = _SETTINGS.GPT4O_INPUT_COST_PER_M
GPT4O_OUTPUT_COST_PER_M: Final[float] = _SETTINGS.GPT4O_OUTPUT_COST_PER_M
CLAUDE_SONNET_INPUT_COST_PER_M: Final[float] = _SETTINGS.CLAUDE_SONNET_INPUT_COST_PER_M
CLAUDE_SONNET_OUTPUT_COST_PER_M: Final[float] = _SETTINGS.CLAUDE_SONNET_OUTPUT_COST_PER_M
CLAUDE_HAIKU_INPUT_COST_PER_M: Final[float] = _SETTINGS.CLAUDE_HAIKU_INPUT_COST_PER_M
CLAUDE_HAIKU_OUTPUT_COST_PER_M: Final[float] = _SETTINGS.CLAUDE_HAIKU_OUTPUT_COST_PER_M
LOCAL_POWER_DRAW_WATTS: Final[float] = _SETTINGS.LOCAL_POWER_DRAW_WATTS
LOCAL_ELECTRICITY_COST_KWH: Final[float] = _SETTINGS.LOCAL_ELECTRICITY_COST_KWH

# Directory & Schema Paths
DATA_DIR: Final[pathlib.Path] = PROJECT_ROOT / "data"
SYNTHETIC_DIR: Final[pathlib.Path] = DATA_DIR / "synthetic"
SQL_DIR: Final[pathlib.Path] = PROJECT_ROOT / "sql"
PROMPT_DIR: Final[pathlib.Path] = PROJECT_ROOT / "prompts"
SCHEMA_SQL_PATH: Final[pathlib.Path] = SQL_DIR / "schema.sql"
CANDIDATE_SQL_PATH: Final[pathlib.Path] = SQL_DIR / "candidate_schema.sql"
ADJUDICATION_SQL_PATH: Final[pathlib.Path] = SQL_DIR / "adjudication_schema.sql"
GOVERNANCE_SQL_PATH: Final[pathlib.Path] = SQL_DIR / "governance_schema.sql"
DUCKDB_PATH: Final[pathlib.Path] = _SETTINGS.DUCKDB_PATH
