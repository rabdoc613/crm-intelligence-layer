"""Unit tests for verify_blocking.py entry point (IFC-003)."""

from __future__ import annotations

from unittest.mock import patch
import verify_blocking
from src.crm_intelligence.errors import DatabaseError
from src.crm_intelligence.schemas import CandidatePair


def test_verify_blocking_cli_success() -> None:
    mock_pair = CandidatePair(
        pair_id="PAIR-001",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        block_type="domain:test.com",
        name_similarity=0.98,
        address_similarity=0.95,
        exact_domain_match=True,
        exact_phone_match=True,
        composite_score=0.95,
    )
    with patch(
        "verify_blocking.generate_candidate_pairs",
        return_value=[mock_pair],
    ):
        code = verify_blocking.main()
        assert code == 0


def test_verify_blocking_cli_zero_candidates() -> None:
    with patch(
        "verify_blocking.generate_candidate_pairs",
        return_value=[],
    ):
        code = verify_blocking.main()
        assert code == 1


def test_verify_blocking_cli_database_error() -> None:
    with patch(
        "verify_blocking.generate_candidate_pairs",
        side_effect=DatabaseError("Connection timeout"),
    ):
        code = verify_blocking.main()
        assert code == 2
