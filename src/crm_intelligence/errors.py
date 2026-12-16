"""Custom Exception Taxonomy for CRM Intelligence Layer.

CRM Intelligence Layer — Phase H0, H1, H2, H3 & H4.
"""

from __future__ import annotations

from typing import ClassVar
from crm_error_core import ConfigurationError, CrmIntelligenceError

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.7.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────

__all__ = [
    "CrmIntelligenceError",
    "ConfigurationError",
    "InvalidInputError",
    "DatabaseError",
    "IngestionError",
    "ServiceUnavailableError",
    "MalformedResponseError",
    "VectorStoreError",
    "AdjudicationError",
    "GovernanceError",
    "FactualityError",
    "PolicyViolationError",
    "OrchestrationError",
    "EvaluationError",
]


class InvalidInputError(CrmIntelligenceError):
    """Raised when function arguments violate input preconditions or type bounds."""

    exit_code: ClassVar[int] = 1


class DatabaseError(CrmIntelligenceError):
    """Raised when relational database operations fail."""

    exit_code: ClassVar[int] = 2


class IngestionError(DatabaseError):
    """Raised when synthetic dataset ingestion into DuckDB fails."""

    exit_code: ClassVar[int] = 2


class ServiceUnavailableError(CrmIntelligenceError):
    """Raised when external daemons (e.g. Ollama localhost) are unreachable."""

    exit_code: ClassVar[int] = 2


class MalformedResponseError(CrmIntelligenceError):
    """Raised when an external API response fails parsing or schema contracts."""

    exit_code: ClassVar[int] = 2


class VectorStoreError(CrmIntelligenceError):
    """Raised when ChromaDB initialization, embedding generation, or querying fails."""

    exit_code: ClassVar[int] = 2


class AdjudicationError(CrmIntelligenceError):
    """Raised when LLM inference, schema validation, or decision persistence fails."""

    exit_code: ClassVar[int] = 2


class GovernanceError(CrmIntelligenceError):
    """Raised when validation gates, transaction commits, or audit logging fail."""

    exit_code: ClassVar[int] = 2


class FactualityError(GovernanceError):
    """Raised when decision output contains hallucinated or foreign entity IDs."""

    exit_code: ClassVar[int] = 1


class PolicyViolationError(GovernanceError):
    """Raised when operational policies reject an automated commit."""

    exit_code: ClassVar[int] = 1


class OrchestrationError(CrmIntelligenceError):
    """Raised when end-to-end multi-hop orchestration or cascade routing fails."""

    exit_code: ClassVar[int] = 2


class EvaluationError(CrmIntelligenceError):
    """Raised when golden set evaluation, metric scoring, or report rendering fails."""

    exit_code: ClassVar[int] = 2
