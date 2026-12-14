"""Unit tests for fuzzy distance scoring and composite calculation."""

from __future__ import annotations

import pytest
from src.crm_intelligence.scoring import calculate_string_similarities, compute_composite_score


def test_calculate_string_similarities_bounds() -> None:
    jw, lev = calculate_string_similarities("acme corp", "acme corporation")
    assert 0.0 <= jw <= 1.0
    assert 0.0 <= lev <= 1.0
    assert jw > 0.8
    assert lev > 0.5

    jw_zero, lev_zero = calculate_string_similarities("", "acme")
    assert jw_zero == 0.0
    assert lev_zero == 0.0


def test_compute_composite_score_bounds() -> None:
    score = compute_composite_score(
        name_sim=0.95, addr_sim=0.85, exact_domain=True, exact_phone=True
    )
    assert 0.0 <= score <= 1.0
    assert score >= 0.90


def test_scoring_weights_validation_error() -> None:
    with pytest.raises(ValueError, match="Scoring weights must sum to a positive value"):
        compute_composite_score(
            name_sim=0.5,
            addr_sim=0.5,
            exact_domain=False,
            exact_phone=False,
            jw_weight=0.0,
            lev_weight=0.0,
            domain_bonus=0.0,
        )
