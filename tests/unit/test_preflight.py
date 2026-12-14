"""Unit tests for Stage 0 preflight verification probe."""

from unittest.mock import patch, MagicMock
import pytest
import requests
from verify_ollama.py import check_ollama_status if False else check_ollama_status  # type check safety
from verify_ollama import check_ollama_status
from src.crm_intelligence.errors import MalformedResponseError, ServiceUnavailableError, ConfigurationError
from src.crm_intelligence.schemas import PreflightReport


def test_preflight_success() -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "models": [{"name": "llama3.2:3b"}, {"name": "nomic-embed-text:latest"}]
    }

    with patch("requests.get", return_value=mock_resp):
        report = check_ollama_status(
            tags_url="http://localhost:11434/api/tags",
            generation_model="llama3.2:3b",
            embedding_model="nomic-embed-text",
        )
        assert isinstance(report, PreflightReport)
        assert report.server_running is True
        assert report.generation_model_available is True
        assert report.embedding_model_available is True
        assert len(report.missing_models) == 0


def test_preflight_daemon_down() -> None:
    with patch("requests.get", side_effect=requests.exceptions.ConnectionError("Connection refused")):
        report = check_ollama_status()
        assert report.server_running is False
        assert report.generation_model_available is False
        assert report.embedding_model_available is False
        assert len(report.missing_models) == 2


def test_preflight_http_503() -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 503
    mock_resp.raise_for_status.side_effect = requests.exceptions.HTTPError("503 Service Unavailable")

    with patch("requests.get", return_value=mock_resp):
        with pytest.raises(ServiceUnavailableError):
            check_ollama_status()


def test_preflight_malformed_json() -> None:
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"bad_key": []}

    with patch("requests.get", return_value=mock_resp):
        with pytest.raises(MalformedResponseError):
            check_ollama_status()


def test_preflight_immutability() -> None:
    report = PreflightReport(
        server_running=True,
        generation_model_available=True,
        embedding_model_available=True,
        missing_models=(),
        discovered_models=("llama3.2:3b",),
        status_message="OK",
    )
    with pytest.raises(Exception):
        report.server_running = False  # Frozen / immutable (FP-014)
