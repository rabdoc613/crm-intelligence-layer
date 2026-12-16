"""Unit and Snapshot Tests for Centralized Configuration (config.py).

CRM Intelligence Layer — Phase H4
"""

from __future__ import annotations

import json
import pytest
from config import (
    ADJUDICATION_MODEL_NAME,
    AUTO_PASS_FLOOR,
    AUTO_REJECT_CEILING,
    BLOCKING_MIN_COMPOSITE_SCORE,
    EMBEDDING_MODEL_NAME,
    PROJECT_ROOT,
    Settings,
    load_settings,
)
from src.crm_intelligence.errors import ConfigurationError


def test_default_settings_valid() -> None:
    settings = load_settings({})
    assert settings.OLLAMA_HOST == "http://localhost:11434"
    assert settings.OLLAMA_MODEL == "llama3.2:3b"
    assert settings.OLLAMA_EMBED_MODEL == "nomic-embed-text"
    assert settings.AUTO_REJECT_CEILING < settings.AUTO_PASS_FLOOR
    assert settings.BLOCKING_MIN_COMPOSITE_SCORE >= settings.AUTO_REJECT_CEILING


def test_invalid_host_scheme_raises() -> None:
    with pytest.raises(ConfigurationError, match="must use http:// or https://"):
        load_settings({"OLLAMA_HOST": "ftp://localhost:11434"})


def test_invalid_timeout_bounds() -> None:
    with pytest.raises(ConfigurationError):
        load_settings({"REQUEST_TIMEOUT_SECONDS": "0"})
    with pytest.raises(ConfigurationError):
        load_settings({"REQUEST_TIMEOUT_SECONDS": "5000"})


def test_cascade_inversion_raises() -> None:
    with pytest.raises(ConfigurationError, match="must be strictly less than"):
        load_settings({"AUTO_REJECT_CEILING": "0.95", "AUTO_PASS_FLOOR": "0.40"})


def test_weights_sum_zero_raises() -> None:
    with pytest.raises(ConfigurationError, match="must sum to > 0.0"):
        load_settings({
            "JARO_WINKLER_WEIGHT": "0.0",
            "LEVENSHTEIN_WEIGHT": "0.0",
            "EXACT_DOMAIN_BONUS": "0.0",
        })


def test_config_snapshot_fixture_parity() -> None:
    fixture_path = PROJECT_ROOT / "tests" / "fixtures" / "config_snapshot.json"
    assert fixture_path.exists()
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert len(fixtures) >= 5

    for f in fixtures:
        inp = f["input"]
        if f["expected_valid"]:
            s = load_settings(inp)
            assert s is not None
        else:
            with pytest.raises(ConfigurationError):
                load_settings(inp)
