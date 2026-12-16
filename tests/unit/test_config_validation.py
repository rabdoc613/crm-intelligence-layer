"""Unit tests for Pydantic v2 Settings validation rules and .env.example parity (P1-4, P2-5)."""

from __future__ import annotations

import pathlib
import pytest
from pydantic import ValidationError
from config import Settings, PROJECT_ROOT


def test_settings_cascade_ordering_validation() -> None:
    """Enforce AUTO_REJECT_CEILING < AUTO_PASS_FLOOR."""
    # Valid default loads cleanly
    s = Settings()
    assert s.AUTO_REJECT_CEILING < s.AUTO_PASS_FLOOR

    # Inverted bounds must fail
    with pytest.raises(ValidationError, match="AUTO_REJECT_CEILING .* must be strictly less than AUTO_PASS_FLOOR"):
        Settings(AUTO_PASS_FLOOR=0.40, AUTO_REJECT_CEILING=0.95)

    # Equal bounds must fail
    with pytest.raises(ValidationError, match="AUTO_REJECT_CEILING .* must be strictly less than AUTO_PASS_FLOOR"):
        Settings(AUTO_PASS_FLOOR=0.70, AUTO_REJECT_CEILING=0.70)


def test_settings_blocking_vs_autoreject_validation() -> None:
    """Enforce BLOCKING_MIN_COMPOSITE_SCORE >= AUTO_REJECT_CEILING."""
    with pytest.raises(ValidationError, match="BLOCKING_MIN_COMPOSITE_SCORE .* must be >= AUTO_REJECT_CEILING"):
        Settings(BLOCKING_MIN_COMPOSITE_SCORE=0.30, AUTO_REJECT_CEILING=0.40)


def test_settings_weights_sum_validation() -> None:
    """Enforce Hop 1 weights sum == 1.0."""
    with pytest.raises(ValidationError, match="Hop 1 feature weights must sum to 1.0"):
        Settings(JARO_WINKLER_WEIGHT=0.60, LEVENSHTEIN_WEIGHT=0.30, EXACT_DOMAIN_BONUS=0.30)


def test_env_example_parity_with_settings_fields() -> None:
    """Verify that all fields in Settings are documented in .env.example."""
    env_example_path = PROJECT_ROOT / ".env.example"
    assert env_example_path.exists(), ".env.example must exist at project root"

    env_lines = env_example_path.read_text(encoding="utf-8").splitlines()
    env_keys = set()
    for line in env_lines:
        line = line.strip()
        if not line or line.startswith("# ──"):
            continue
        # Strip leading comment for commented path overrides
        if line.startswith("#"):
            line = line.lstrip("#").strip()
        if "=" in line:
            key = line.split("=", 1)[0].strip()
            env_keys.add(key)

    settings_fields = set(Settings.model_fields.keys())
    missing_from_env = settings_fields - env_keys
    assert not missing_from_env, f"Fields in Settings missing from .env.example: {missing_from_env}"
