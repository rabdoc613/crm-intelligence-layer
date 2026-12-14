
"""Unit Tests for Adjudicator Prompt Formatting and Schema Validation."""

from __future__ import annotations

import pytest

from src.crm_intelligence.adjudicator import (
    format_adjudication_prompt,
    validate_adjudication_response,
)
from src.crm_intelligence.errors import AdjudicationError
from src.crm_intelligence.schemas import (
    HybridContextPayload,
    StructuredAccountContext,
    TextChunk,
)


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


def test_format_adjudication_prompt_structure(sample_context: HybridContextPayload) -> None:
    sys_p, usr_p = format_adjudication_prompt(sample_context)
    assert "You are an expert CRM Data Quality" in sys_p
    assert "Acme Corp" in usr_p
    assert "Acme Corporation" in usr_p
    assert "User reported login issues" in usr_p


def test_validate_adjudication_response_valid() -> None:
    valid_payload = {
        "decision": "MERGE",
        "confidence": 0.95,
        "rationale": "Identical names and domains.",
        "referenced_entities": ["ACC-001", "ACC-002"],
        "dominant_signal": "domain",
    }
    validated = validate_adjudication_response(valid_payload, {"ACC-001", "ACC-002"})
    assert validated["decision"] == "MERGE"


def test_validate_adjudication_response_invalid_enum() -> None:
    invalid_payload = {
        "decision": "INVALID_DECISION",
        "confidence": 0.95,
        "rationale": "Test",
        "referenced_entities": ["ACC-001"],
        "dominant_signal": "domain",
    }
    with pytest.raises(AdjudicationError, match="violated JSON schema"):
        validate_adjudication_response(invalid_payload, {"ACC-001", "ACC-002"})
