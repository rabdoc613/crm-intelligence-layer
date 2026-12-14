"""Custom Exception Taxonomy for CRM Intelligence Layer.

CRM Intelligence Layer — Phase H0, H1 & H2.
"""

from __future__ import annotations

__version__ = "1.3.0"
__canonical__ = True


class CrmIntelligenceError(Exception):
    """Base exception for all CRM Intelligence Layer errors."""


class ConfigurationError(CrmIntelligenceError):
    """Raised when environment settings or configuration paths fail validation."""


class DatabaseError(CrmIntelligenceError):
    """Raised when relational database operations fail."""


class IngestionError(DatabaseError):
    """Raised when synthetic dataset ingestion into DuckDB fails."""


class ServiceUnavailableError(CrmIntelligenceError):
    """Raised when external daemons (e.g. Ollama localhost) are unreachable."""


class MalformedResponseError(CrmIntelligenceError):
    """Raised when an external API response fails parsing or schema contracts."""


class InvalidInputError(CrmIntelligenceError):
    """Raised when function arguments violate input preconditions or type bounds."""


class VectorStoreError(CrmIntelligenceError):
    """Raised when ChromaDB initialization, embedding generation, or querying fails."""


class AdjudicationError(CrmIntelligenceError):
    """Raised when LLM inference, schema validation, or decision persistence fails."""