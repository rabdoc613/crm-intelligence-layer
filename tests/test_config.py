"""Unit tests for config boundary validation against JSON snapshot fixtures."""

import json
import pytest
from config import PROJECT_ROOT, load_settings, Settings
from src.crm_intelligence.errors import ConfigurationError


def test_config_fixtures() -> None:
    fixture_path = PROJECT_ROOT / "tests" / "fixtures" / "config_snapshot.json"
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))

    for f in fixtures:
        raw_input = f["input"]
        expected = f["expected_output"]
        if expected["valid"]:
            settings = load_settings(raw_input)
            assert isinstance(settings, Settings)
            assert settings.REQUEST_TIMEOUT_SECONDS == expected["timeout"]
        else:
            with pytest.raises(ConfigurationError):
                load_settings(raw_input)


def test_project_root_deterministic() -> None:
    assert PROJECT_ROOT.exists()
    assert (PROJECT_ROOT / "config.py").exists()
