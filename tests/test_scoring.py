"""Unit tests for deterministic scoring metrics and composite score calculation."""

from __future__ import annotations

from unittest.mock import patch
import pytest

from src.crm_intelligence.scoring import (
    calculate_string_similarities,
    compute_composite_score,
)


def test_calculate_string_similarities_bounds() -> None:
    jw, lev = calculate_string_similarities("Acme Corp", "Acme Corporation")
    assert 0.0 <= jw <= 1.0
    assert 0.0 <= lev <= 1.0

    jw_empty, lev_empty = calculate_string_similarities(None, "Acme")
    assert jw_empty == 0.0
    assert lev_empty == 0.0


@patch("jellyfish.jaro_winkler_similarity", side_effect=RuntimeError("jellyfish fail"))
def test_calculate_string_similarities_jw_exception(_mock_jw: patch) -> None:
    jw, lev = calculate_string_similarities("Acme", "Acme")
    assert jw == 0.0
    assert lev == 1.0


@patch("Levenshtein.ratio", side_effect=RuntimeError("levenshtein fail"))
def test_calculate_string_similarities_lev_exception(_mock_lev: patch) -> None:
    jw, lev = calculate_string_similarities("Acme", "Acme")
    assert jw == 1.0
    assert lev == 0.0


def test_compute_composite_score_bounds() -> None:
    score = compute_composite_score(
        name_sim=0.9,
        addr_sim=0.8,
        exact_domain=True,
        exact_phone=False,
    )
    assert 0.0 <= score <= 1.0


def test_compute_composite_score_phone_only_boost() -> None:
    score_no_match = compute_composite_score(
        name_sim=0.5,
        addr_sim=0.5,
        exact_domain=False,
        exact_phone=False,
    )
    score_phone_boost = compute_composite_score(
        name_sim=0.5,
        addr_sim=0.5,
        exact_domain=False,
        exact_phone=True,
    )
    # Phone match without domain should apply half domain bonus (0.10)
    assert score_phone_boost == pytest.approx(score_no_match + 0.10)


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
