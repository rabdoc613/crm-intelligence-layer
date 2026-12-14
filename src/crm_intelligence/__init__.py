"""RySD CRM Intelligence Layer Core Package."""

from src.crm_intelligence.blocking import (
    build_blocking_index,
    extract_phone_digits,
    generate_phonetic_key,
    normalize_company_name,
    normalize_domain,
)
from src.crm_intelligence.candidate_pipeline import generate_candidate_pairs
from src.crm_intelligence.db import get_db_connection, init_schema
from src.crm_intelligence.errors import (
    ConfigurationError,
    CrmIntelligenceError,
    DatabaseError,
    IngestionError,
    InvalidInputError,
    MalformedResponseError,
    ServiceUnavailableError,
)
from src.crm_intelligence.schemas import (
    CandidatePair,
    NormalizedAccount,
    OllamaModelTag,
    OllamaTagsResponse,
    PreflightReport,
)
from src.crm_intelligence.scoring import calculate_string_similarities, compute_composite_score

__version__ = "1.2.0"
__canonical__ = True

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
    "NormalizedAccount",
    "CandidatePair",
    "normalize_company_name",
    "normalize_domain",
    "extract_phone_digits",
    "generate_phonetic_key",
    "build_blocking_index",
    "calculate_string_similarities",
    "compute_composite_score",
    "generate_candidate_pairs",
    "get_db_connection",
    "init_schema",
]
