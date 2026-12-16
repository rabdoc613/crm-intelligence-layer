"""Unit tests for config boundary validation against JSON snapshot fixtures."""

from __future__ import annotations

import json

import pytest

from config import PROJECT_ROOT, Settings, load_settings
from src.crm_intelligence.errors import ConfigurationError


def test_config_fixtures() -> None:
    fixture_path = PROJECT_ROOT / "tests" / "fixtures" / "config_snapshot.json"
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))
    assert len(fixtures) >= 5

    for f in fixtures:
        raw_input = f["input"]
        expected = f["expected_output"]
        if expected["valid"]:
            settings = load_settings(raw_input)
            assert isinstance(settings, Settings)
            assert settings.REQUEST_TIMEOUT_SECONDS == expected["timeout"]
            assert settings.OLLAMA_HOST.rstrip("/") == expected["base_url"]
        else:
            with pytest.raises(ConfigurationError) as excinfo:
                load_settings(raw_input)
            assert type(excinfo.value).__name__ == expected["error_type"]


def test_project_root_deterministic() -> None:
    assert PROJECT_ROOT.exists()
    assert (PROJECT_ROOT / "config.py").exists()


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
        load_settings(
            {
                "JARO_WINKLER_WEIGHT": "0.0",
                "LEVENSHTEIN_WEIGHT": "0.0",
                "EXACT_DOMAIN_BONUS": "0.0",
            }
        )
