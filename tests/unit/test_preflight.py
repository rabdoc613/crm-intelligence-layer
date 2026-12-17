"""
Unit test suite and SC-005 seam verification for config and preflight probe.

Fixture-driven contract tests load tests/fixtures/preflight_fixtures.json so
every JSON record is an executable contract (IFC-004).
"""

import json
from dataclasses import FrozenInstanceError
from typing import Any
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

FIXTURE_PATH = PROJECT_ROOT / "tests" / "fixtures" / "preflight_fixtures.json"
FIXTURES: list[dict[str, Any]] = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))

REQUIRED_FIXTURE_KEYS = {
    "fixture_id",
    "stage",
    "spec_version",
    "created_by",
    "created_date",
    "synthetic",
    "input",
    "expected_output",
}


def _ok_response(models: list[dict[str, str]]) -> MagicMock:
    """Build a mock HTTP 200 response carrying the given model inventory."""
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"models": models}
    return resp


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
    mock_get.return_value = _ok_response(
        [{"name": "llama3.2:3b"}, {"name": "nomic-embed-text:latest"}]
    )

    report = check_ollama_status()
    assert report.server_running is True
    assert report.generation_model_available is True
    assert report.embedding_model_available is True
    assert len(report.missing_models) == 0

    assert main() == 0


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

    assert main() == 2


@patch("verify_ollama.requests.get")
def test_check_ollama_status_missing_model(mock_get: MagicMock) -> None:
    """Test preflight reporting when one required model is missing from inventory."""
    mock_get.return_value = _ok_response([{"name": "llama3.2:3b"}])

    report = check_ollama_status()
    assert report.server_running is True
    assert report.generation_model_available is True
    assert report.embedding_model_available is False
    assert report.missing_models == ["nomic-embed-text"]

    assert main() == 1


@patch("verify_ollama.requests.get")
def test_check_ollama_status_near_miss_tags_rejected(mock_get: MagicMock) -> None:
    """Regression: llama3.2:1b and llama3.2:latest must NOT satisfy a llama3.2:3b requirement."""
    mock_get.return_value = _ok_response(
        [
            {"name": "llama3.2:1b"},
            {"name": "llama3.2:latest"},
            {"name": "nomic-embed-text:latest"},
        ]
    )

    report = check_ollama_status()
    assert report.generation_model_available is False
    assert report.embedding_model_available is True
    assert report.missing_models == ["llama3.2:3b"]

    assert main() == 1


@patch("verify_ollama.requests.get")
def test_check_ollama_status_http_error(mock_get: MagicMock) -> None:
    """HTTP 5xx from the daemon raises RuntimeError; main() maps it to exit code 2."""
    mock_resp = MagicMock()
    mock_resp.status_code = 500
    mock_resp.raise_for_status.side_effect = requests.exceptions.HTTPError("500 Server Error")
    mock_get.return_value = mock_resp

    with pytest.raises(RuntimeError, match="HTTP 500"):
        check_ollama_status()

    assert main() == 2


def test_check_ollama_status_invalid_inputs() -> None:
    """Test that check_ollama_status raises ValueError for empty arguments."""
    with pytest.raises(ValueError, match="tags_url"):
        check_ollama_status(tags_url="")

    with pytest.raises(ValueError, match="timeout"):
        check_ollama_status(timeout=0)


def test_fixture_schema_conformance() -> None:
    """IFC-004: fixture file has >=5 records and every record carries the spec 7.4 keys."""
    assert len(FIXTURES) >= 5
    for fx in FIXTURES:
        missing_keys = REQUIRED_FIXTURE_KEYS - set(fx)
        assert not missing_keys, f"{fx.get('fixture_id')} missing keys: {sorted(missing_keys)}"
        assert fx["synthetic"] is True


@pytest.mark.parametrize("fx", FIXTURES, ids=[f["fixture_id"] for f in FIXTURES])
def test_fixture_contract(fx: dict[str, Any]) -> None:
    """Each JSON fixture record is an executable input/expected_output contract."""
    inp: dict[str, Any] = fx["input"]
    exp: dict[str, Any] = fx["expected_output"]

    with patch("verify_ollama.requests.get") as mock_get:
        if inp.get("mock_connection_error"):
            mock_get.side_effect = requests.exceptions.ConnectionError("refused")
        else:
            resp = MagicMock()
            resp.status_code = inp["mock_response_code"]
            resp.json.return_value = inp["mock_payload"]
            mock_get.return_value = resp

        report = check_ollama_status(
            tags_url=inp["tags_url"],
            generation_model=inp["generation_model"],
            embedding_model=inp["embedding_model"],
        )
        exit_code = main()

    assert report.server_running is exp["server_running"]
    assert report.generation_model_available is exp["generation_model_available"]
    assert report.embedding_model_available is exp["embedding_model_available"]
    assert report.missing_models == exp["missing_models"]
    assert exit_code == exp["exit_code"]