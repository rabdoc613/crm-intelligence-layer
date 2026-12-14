"""Canonical exception taxonomy for RySD CRM Intelligence Layer."""

from __future__ import annotations

__version__ = "1.0.0"
__canonical__ = True


class CrmIntelligenceError(Exception):
    """Base exception for all domain errors. Default exit code 2."""
    exit_code: int = 2


class ConfigurationError(CrmIntelligenceError):
    """Raised on invalid environment variables or path anchoring failures."""
    exit_code: int = 1


class InvalidInputError(CrmIntelligenceError):
    """Raised when input records or CSV headers fail structural contracts."""
    exit_code: int = 1


class ServiceUnavailableError(CrmIntelligenceError):
    """Raised when external daemon (Ollama) is offline or times out."""
    exit_code: int = 2


class MalformedResponseError(CrmIntelligenceError):
    """Raised when external daemon returns non-JSON or schema-invalid payloads."""
    exit_code: int = 2


class DatabaseError(CrmIntelligenceError):
    """Raised on internal DuckDB SQL or transaction aborts."""
    exit_code: int = 2


class IngestionError(DatabaseError):
    """Raised when transactional CSV ingestion aborts and rolls back."""
    exit_code: int = 2
