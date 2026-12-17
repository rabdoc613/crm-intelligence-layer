"""Unit Tests for Gate 3c Deterministic Enterprise Policy Rules."""

from __future__ import annotations

from src.crm_intelligence.policy_gate import evaluate_policy_rules
from src.crm_intelligence.schemas import StructuredAccountContext


def _make_context(
    account_id: str = "ACC-001",
    active_mrr: float = 1000.0,
    country: str = "US",
) -> StructuredAccountContext:
    return StructuredAccountContext(
        account_id=account_id,
        name="Acme Corp",
        domain="acme.com",
        phone="+15551234567",
        billing_address="123 Main St",
        industry="SaaS",
        source_system="Salesforce",
        ticket_count=10,
        contact_email_domains=("acme.com",),
        active_mrr_usd=active_mrr,
        billing_country=country,
    )


def test_policy_gate_clean_pass() -> None:
    src = _make_context("ACC-001", active_mrr=1000.0, country="US")
    tgt = _make_context("ACC-002", active_mrr=500.0, country="US")
    passed, reason = evaluate_policy_rules(src, tgt, "MERGE", 0.95)
    assert passed is True
    assert reason is None


def test_policy_gate_passes_on_same_region() -> None:
    src = _make_context("ACC-001", active_mrr=1000.0, country="US")
    tgt = _make_context("ACC-002", active_mrr=1000.0, country="US")
    passed, reason = evaluate_policy_rules(src, tgt, "MERGE", 0.95)
    assert passed is True
    assert reason is None


def test_policy_gate_high_arr_override() -> None:
    src = _make_context("ACC-001", active_mrr=22000.0, country="US")  # ARR = 264k
    tgt = _make_context("ACC-002", active_mrr=100.0, country="US")
    passed, reason = evaluate_policy_rules(src, tgt, "MERGE", 0.95)
    assert passed is False
    assert reason == "POLICY_HIGH_ARR"


def test_policy_gate_cross_region_override() -> None:
    src = _make_context("ACC-001", active_mrr=1000.0, country="US")
    tgt = _make_context("ACC-002", active_mrr=1000.0, country="UK")
    passed, reason = evaluate_policy_rules(src, tgt, "MERGE", 0.95)
    assert passed is False
    assert reason == "POLICY_CROSS_REGION"


def test_policy_gate_triggers_on_cross_region() -> None:
    src = _make_context("ACC-001", active_mrr=1000.0, country="US")
    tgt = _make_context("ACC-002", active_mrr=1000.0, country="CA")
    passed, reason = evaluate_policy_rules(src, tgt, "MERGE", 0.95)
    assert passed is False
    assert reason == "POLICY_CROSS_REGION"


def test_policy_gate_confidence_floor() -> None:
    src = _make_context("ACC-001", active_mrr=1000.0, country="US")
    tgt = _make_context("ACC-002", active_mrr=1000.0, country="US")
    passed, reason = evaluate_policy_rules(src, tgt, "MERGE", 0.65)
    assert passed is False
    assert reason == "LOW_CONFIDENCE"


def test_policy_gate_explicit_needs_human() -> None:
    src = _make_context("ACC-001", active_mrr=1000.0, country="US")
    tgt = _make_context("ACC-002", active_mrr=1000.0, country="US")
    passed, reason = evaluate_policy_rules(src, tgt, "NEEDS_HUMAN", 0.95)
    assert passed is False
    assert reason == "LLM_NEEDS_HUMAN"
