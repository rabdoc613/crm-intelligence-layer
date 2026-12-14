
"""Unit tests verifying canonical error taxonomy and exit codes."""

from src.crm_intelligence.errors import (
    CrmIntelligenceError,
    ConfigurationError,
    InvalidInputError,
    ServiceUnavailableError,
    MalformedResponseError,
    DatabaseError,
    IngestionError,
)


def test_error_hierarchy() -> None:
    assert issubclass(ConfigurationError, CrmIntelligenceError)
    assert issubclass(InvalidInputError, CrmIntelligenceError)
    assert issubclass(ServiceUnavailableError, CrmIntelligenceError)
    assert issubclass(MalformedResponseError, CrmIntelligenceError)
    assert issubclass(DatabaseError, CrmIntelligenceError)
    assert issubclass(IngestionError, DatabaseError)


def test_error_exit_codes() -> None:
    assert ConfigurationError.exit_code == 1
    assert InvalidInputError.exit_code == 1
    assert ServiceUnavailableError.exit_code == 2
    assert MalformedResponseError.exit_code == 2
    assert DatabaseError.exit_code == 2
    assert IngestionError.exit_code == 2
