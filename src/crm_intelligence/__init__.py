"""RySD CRM Intelligence Layer Core Package."""

from src.crm_intelligence.errors import (
    CrmIntelligenceError,
    ConfigurationError,
    InvalidInputError,
    ServiceUnavailableError,
    MalformedResponseError,
    DatabaseError,
    IngestionError,
)
from src.crm_intelligence.schemas import (
    OllamaModelTag,
    OllamaTagsResponse,
    PreflightReport,
)

__all__ = [
    "CrmIntelligenceError",
    "ConfigurationError",
    "InvalidInputError",
    "ServiceUnavailableError",
    "MalformedResponseError",
    "DatabaseError",
    "IngestionError",
    "OllamaModelTag",
    "OllamaTagsResponse",
    "PreflightReport",
]
