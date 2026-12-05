"""
Unit test suite and SC-005 seam verification for config and preflight probe.
"""

from dataclasses import FrozenInstanceError
from unittest.mock import MagicMock, patch
import pytest
import requests

from config import (
    PROJECT_ROOT,
    OLLAMA_BASE_URL,
    TAGS_ENDPOINT,
    OLLAMA_GENERATION_MODEL,
    OLLAMA_EMBEDDING_MODEL,
    REQUEST_TIMEOUT_SECONDS,
)
from verify_ollama import PreflightReport, check_ollama_status, main


def test_config_project_root_resolution() -> None:
    """Verify that PROJECT_ROOT resolves to an existing directory containing project files."""
    assert PROJECT_ROOT.exists()
    assert PROJECT_ROOT.is_dir()
    assert (PROJECT_ROOT / "requirements.txt").exists() or (PROJECT_ROOT / "README.md").exists()
    assert OLLAMA_BASE_URL.startswith("http")
    assert TAGS_ENDPOINT.endswith("/api/tags")
    assert OLLAMA_GENERATION_MODEL == "llama3.2:3b"
    assert OLLAMA_EMBEDDING_MODEL == "nomic-embed-text"
    assert REQUEST_TIMEOUT_SECONDS > 0


def test_preflight_dataclass_immutability() -> None:
    """SC-005 Seam test: ensure PreflightReport is frozen against mutation."""
    report = PreflightReport(
        server_running=True,
        generation_model_available=True,
        embedding_model_available=True,
        missing_models=[],
        discovered_models=["llama3.2:3b", "nomic-embed-text"],
        status_message="OK",
    )
    with pytest.raises(FrozenInstanceError):
        report.server_running = False  # type: ignore[misc]


@patch("verify_ollama.requests.get")
def test_check_ollama_status_success(mock_get: MagicMock) -> None:
    """Test successful preflight verification with both required models present."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "models": [{"name": "llama3.2:3b"}, {"name": "nomic-embed-text:latest"}]
    }
    mock_get.return_value = mock_resp

    report = check_ollama_status()
    assert report.server_running is True
    assert report.generation_model_available is True
    assert report.embedding_model_available is True
    assert len(report.missing_models) == 0

    exit_code = main()
    assert exit_code == 0


@patch("verify_ollama.requests.get")
def test_check_ollama_status_connection_error(mock_get: MagicMock) -> None:
    """Test preflight handling when Ollama daemon is unreachable (ConnectionError)."""
    mock_get.side_effect = requests.exceptions.ConnectionError("Connection refused")

    report = check_ollama_status()
    assert report.server_running is False
    assert report.generation_model_available is False
    assert report.embedding_model_available is False
    assert "llama3.2:3b" in report.missing_models
    assert "nomic-embed-text" in report.missing_models

    exit_code = main()
    assert exit_code == 2


@patch("verify_ollama.requests.get")
def test_check_ollama_status_missing_model(mock_get: MagicMock) -> None:
    """Test preflight reporting when one required model is missing from inventory."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "models": [{"name": "llama3.2:3b"}]
    }
    mock_get.return_value = mock_resp

    report = check_ollama_status()
    assert report.server_running is True
    assert report.generation_model_available is True
    assert report.embedding_model_available is False
    assert report.missing_models == ["nomic-embed-text"]

    exit_code = main()
    assert exit_code == 1


def test_check_ollama_status_invalid_inputs() -> None:
    """Test that check_ollama_status raises ValueError for empty arguments."""
    with pytest.raises(ValueError, match="tags_url"):
        check_ollama_status(tags_url="")

    with pytest.raises(ValueError, match="timeout"):
        check_ollama_status(timeout=0)