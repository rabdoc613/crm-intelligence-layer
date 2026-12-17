"""Unit tests for adjudicator prompt rendering, schema validation and the Ollama call path."""

from __future__ import annotations

import json
import pathlib
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import requests

from config import ADJUDICATION_SEED
from src.crm_intelligence.adjudicator import (
    adjudicate_candidate_pair,
    format_adjudication_prompt,
    validate_adjudication_response,
)
from src.crm_intelligence.errors import (
    AdjudicationError,
    ConfigurationError,
    InvalidInputError,
    ServiceUnavailableError,
)
from src.crm_intelligence.schemas import (
    HybridContextPayload,
    StructuredAccountContext,
    TextChunk,
)

POST = "src.crm_intelligence.adjudicator.requests.post"
SLEEP = "src.crm_intelligence.adjudicator.time.sleep"


@pytest.fixture
def sample_context() -> HybridContextPayload:
    src = StructuredAccountContext(
        account_id="ACC-001",
        name="Acme Corp",
        domain="acme.com",
        phone="555-1234",
        billing_address="123 Main St",
        industry="Tech",
        source_system="Salesforce",
        ticket_count=3,
        contact_email_domains=("acme.com",),
        active_mrr_usd=1200.0,
        billing_country="US",
    )
    tgt = StructuredAccountContext(
        account_id="ACC-002",
        name="Acme Corporation",
        domain="acme.com",
        phone="555-1234",
        billing_address="123 Main St",
        industry="Tech",
        source_system="HubSpot",
        ticket_count=1,
        contact_email_domains=("acme.com",),
        active_mrr_usd=0.0,
        billing_country="US",
    )
    chunk = TextChunk(
        chunk_id="chk-1",
        source_type="ticket_body",
        source_id="TCK-1",
        account_id="ACC-001",
        chunk_index=0,
        text_content="User reported login issues with acme domain.",
    )
    return HybridContextPayload(
        candidate_pair_id="PAIR-001",
        source_account=src,
        target_account=tgt,
        retrieved_chunks=(chunk,),
        retrieval_latency_ms=12,
    )


def _valid_llm_json(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "decision": "MERGE",
        "confidence": 0.9,
        "rationale": "Identical domains.",
        "referenced_entities": ["ACC-001", "ACC-002"],
        "dominant_signal": "domain",
    }
    body.update(overrides)
    return body


def _ollama_response(llm_text: str) -> MagicMock:
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {
        "response": llm_text,
        "prompt_eval_count": 100,
        "eval_count": 40,
    }
    return resp


# ── format_adjudication_prompt ───────────────────────────────────────────────
def test_format_adjudication_prompt_structure(sample_context: HybridContextPayload) -> None:
    sys_p, usr_p = format_adjudication_prompt(sample_context)
    assert "You are an expert CRM Data Quality" in sys_p
    assert "Acme Corp" in usr_p
    assert "Acme Corporation" in usr_p
    assert "User reported login issues" in usr_p


def test_format_prompt_without_chunks_uses_placeholder(
    sample_context: HybridContextPayload,
) -> None:
    empty = HybridContextPayload(
        candidate_pair_id="PAIR-009",
        source_account=sample_context.source_account,
        target_account=sample_context.target_account,
    )
    _, usr_p = format_adjudication_prompt(empty)
    assert "No additional unstructured ticket or note context" in usr_p


def test_format_prompt_missing_template_raises(
    sample_context: HybridContextPayload, tmp_path: pathlib.Path
) -> None:
    with pytest.raises(ConfigurationError, match="not found"):
        format_adjudication_prompt(sample_context, tmp_path / "nope.md")


def test_format_prompt_missing_frontmatter_raises(
    sample_context: HybridContextPayload, tmp_path: pathlib.Path
) -> None:
    bad = tmp_path / "bad.md"
    bad.write_text("no frontmatter delimiters here", encoding="utf-8")
    with pytest.raises(ConfigurationError, match="frontmatter"):
        format_adjudication_prompt(sample_context, bad)


# ── validate_adjudication_response ───────────────────────────────────────────
def test_validate_adjudication_response_valid() -> None:
    validated = validate_adjudication_response(_valid_llm_json(), {"ACC-001", "ACC-002"})
    assert validated["decision"] == "MERGE"


def test_validate_adjudication_response_invalid_enum() -> None:
    with pytest.raises(AdjudicationError, match="violated JSON schema"):
        validate_adjudication_response(
            _valid_llm_json(decision="INVALID_DECISION"), {"ACC-001", "ACC-002"}
        )


def test_validate_rejects_confidence_out_of_range() -> None:
    with pytest.raises(AdjudicationError):
        validate_adjudication_response(_valid_llm_json(confidence=1.5), {"ACC-001"})


def test_validate_rejects_extra_keys() -> None:
    with pytest.raises(AdjudicationError):
        validate_adjudication_response(_valid_llm_json(extra="x"), {"ACC-001"})


def test_validate_warns_and_preserves_raw_unknown_entity(
    caplog: pytest.LogCaptureFixture,
) -> None:
    payload = _valid_llm_json(referenced_entities=["ACC-001", "stranger.com"])
    with caplog.at_level("WARNING"):
        result = validate_adjudication_response(payload, {"ACC-001", "ACC-002"})
    assert result["decision"] == "MERGE"
    assert "stranger.com" in caplog.text
    assert result["referenced_entities"] == ["ACC-001", "stranger.com"]


# ── adjudicate_candidate_pair: success path ──────────────────────────────────
@patch(POST)
def test_adjudicate_success(mock_post: MagicMock, sample_context: HybridContextPayload) -> None:
    mock_post.return_value = _ollama_response(json.dumps(_valid_llm_json()))

    d = adjudicate_candidate_pair(sample_context)

    assert d.decision == "MERGE"
    assert d.confidence == pytest.approx(0.9)
    assert d.dominant_signal == "domain"
    assert d.candidate_pair_id == "PAIR-001"
    assert set(d.referenced_entities) == {"ACC-001", "ACC-002"}
    assert d.input_tokens == 100
    assert d.output_tokens == 40
    assert d.retrieval_latency_ms == 12
    assert d.prompt_version == "1.0.0"
    assert d.decision_id.startswith("adj_PAIR-001_")


@patch(POST)
def test_adjudicate_sends_deterministic_options(
    mock_post: MagicMock, sample_context: HybridContextPayload
) -> None:
    mock_post.return_value = _ollama_response(json.dumps(_valid_llm_json()))
    adjudicate_candidate_pair(sample_context)

    sent: dict[str, Any] = mock_post.call_args.kwargs["json"]
    assert sent["format"] == "json"
    assert sent["stream"] is False
    assert sent["options"]["seed"] == ADJUDICATION_SEED


@patch(POST)
def test_adjudicate_emits_raw_hallucinated_entities(
    mock_post: MagicMock, sample_context: HybridContextPayload
) -> None:
    mock_post.return_value = _ollama_response(
        json.dumps(_valid_llm_json(referenced_entities=["ACC-001", "ACC-9999_INVENTED"]))
    )
    d = adjudicate_candidate_pair(sample_context)
    assert d.referenced_entities == ("ACC-001", "ACC-9999_INVENTED")


def test_adjudicate_null_context_raises_invalid_input() -> None:
    with pytest.raises(InvalidInputError, match="Context payload cannot be None"):
        adjudicate_candidate_pair(None)  # type: ignore[arg-type]


# ── adjudicate_candidate_pair: safe-fallback path ────────────────────────────
@pytest.mark.parametrize(
    "llm_text",
    [
        "this is not json",
        json.dumps({"decision": "MAYBE"}),
        json.dumps(_valid_llm_json(confidence=7)),
    ],
)
@patch(POST)
def test_adjudicate_malformed_output_returns_safe_fallback(
    mock_post: MagicMock, llm_text: str, sample_context: HybridContextPayload
) -> None:
    mock_post.return_value = _ollama_response(llm_text)

    d = adjudicate_candidate_pair(sample_context)

    assert d.decision == "NEEDS_HUMAN"
    assert d.confidence == 0.0
    assert d.rationale.startswith("Fallback adjudication")


# ── adjudicate_candidate_pair: transport errors ──────────────────────────────
@patch(SLEEP)
@patch(POST)
def test_adjudicate_retry_exhaustion_raises_service_unavailable(
    mock_post: MagicMock, mock_sleep: MagicMock, sample_context: HybridContextPayload
) -> None:
    mock_post.side_effect = requests.exceptions.ConnectionError("down")
    with pytest.raises(ServiceUnavailableError):
        adjudicate_candidate_pair(sample_context)
    assert mock_post.call_count == 3
    assert mock_sleep.call_count == 2


@patch(SLEEP)
@patch(POST)
def test_adjudicate_recovers_after_transient_timeout(
    mock_post: MagicMock, mock_sleep: MagicMock, sample_context: HybridContextPayload
) -> None:
    mock_post.side_effect = [
        requests.exceptions.Timeout("slow"),
        _ollama_response(json.dumps(_valid_llm_json())),
    ]
    d = adjudicate_candidate_pair(sample_context)
    assert d.decision == "MERGE"
    assert mock_post.call_count == 2
    assert mock_sleep.call_count == 1


@patch(POST)
def test_adjudicate_http_error_raises_adjudication_error(
    mock_post: MagicMock, sample_context: HybridContextPayload
) -> None:
    resp = MagicMock()
    resp.raise_for_status.side_effect = requests.exceptions.HTTPError("500")
    mock_post.return_value = resp
    with pytest.raises(AdjudicationError, match="HTTP error"):
        adjudicate_candidate_pair(sample_context)


@patch(POST)
def test_adjudicate_unexpected_error_raises_adjudication_error(
    mock_post: MagicMock, sample_context: HybridContextPayload
) -> None:
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.side_effect = ValueError("not json at transport level")
    mock_post.return_value = resp
    with pytest.raises(AdjudicationError, match="Unexpected error"):
        adjudicate_candidate_pair(sample_context)
