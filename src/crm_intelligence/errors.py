"""Custom Exception Taxonomy for CRM Intelligence Layer.

CRM Intelligence Layer — Phase H0, H1 & H2.
"""

from __future__ import annotations

from typing import ClassVar

__version__ = "1.4.0"
__canonical__ = True


class CrmIntelligenceError(Exception):
    """Base exception for all CRM Intelligence Layer errors."""

    exit_code: ClassVar[int] = 2


class ConfigurationError(CrmIntelligenceError):
    """Raised when environment settings or configuration paths fail validation."""

    exit_code: ClassVar[int] = 1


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