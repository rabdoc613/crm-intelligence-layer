"""Deterministic similarity metrics and composite duplicate scoring."""

from __future__ import annotations

import Levenshtein
import jellyfish
from config import EXACT_DOMAIN_BONUS, JARO_WINKLER_WEIGHT, LEVENSHTEIN_WEIGHT

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.1.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────


def calculate_string_similarities(str_a: str | None, str_b: str | None) -> tuple[float, float]:
    """Compute normalized Jaro-Winkler and Levenshtein similarity metrics.

    Args:
        str_a: First normalized comparison string.
        str_b: Second normalized comparison string.

    Returns:
        Tuple of (jaro_winkler_score, levenshtein_ratio) bounded [0.0, 1.0].
    """
    if not str_a or not str_b:
        return (0.0, 0.0)
    try:
        jw_score = float(jellyfish.jaro_winkler_similarity(str_a, str_b))
    except Exception:
        jw_score = 0.0

    try:
        lev_score = float(Levenshtein.ratio(str_a, str_b))
    except Exception:
        lev_score = 0.0

    return (max(0.0, min(1.0, jw_score)), max(0.0, min(1.0, lev_score)))


def compute_composite_score(
    name_sim: float,
    addr_sim: float,
    exact_domain: bool,
    exact_phone: bool,
    jw_weight: float = JARO_WINKLER_WEIGHT,
    lev_weight: float = LEVENSHTEIN_WEIGHT,
    domain_bonus: float = EXACT_DOMAIN_BONUS,
) -> float:
    """Compute weighted composite duplicate probability score.

    Args:
        name_sim: Jaro-Winkler name similarity in [0.0, 1.0].
        addr_sim: Levenshtein address similarity in [0.0, 1.0].
        exact_domain: Flag indicating exact normalized domain match.
        exact_phone: Flag indicating exact phone suffix match.
        jw_weight: Weight assigned to name similarity. Defaults to 0.50.
        lev_weight: Weight assigned to address similarity. Defaults to 0.30.
        domain_bonus: Weight bonus assigned to exact domain match. Defaults to 0.20.

    Returns:
        Float composite score bounded [0.0, 1.0].

    Raises:
        ValueError: If weights sum to <= 0.0.
    """
    total_weights = jw_weight + lev_weight + domain_bonus
    if total_weights <= 0.0:
        raise ValueError("Scoring weights must sum to a positive value > 0.0")

    score = (name_sim * jw_weight) + (addr_sim * lev_weight)
    if exact_domain:
        score += domain_bonus

    # If exact phone match occurs and domain is absent, apply secondary boost
    if exact_phone and not exact_domain:
        score += domain_bonus * 0.5

    return float(max(0.0, min(1.0, score)))
