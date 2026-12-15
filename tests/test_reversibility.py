"""Unit Tests for Gate 3d Single-Step Action Reversibility."""

from __future__ import annotations

import pytest
from src.crm_intelligence.reversibility import check_action_reversibility


def test_reversibility_clean_pass() -> None:
    passed, reason = check_action_reversibility(10, 20, "MERGE", max_tickets=100)
    assert passed is True
    assert reason is None


def test_reversibility_high_ticket_volume_source() -> None:
    passed, reason = check_action_reversibility(105, 5, "MERGE", max_tickets=100)
    assert passed is False
    assert reason == "IRREVERSIBLE_ACTION"


def test_reversibility_high_ticket_volume_target() -> None:
    passed, reason = check_action_reversibility(5, 120, "MERGE", max_tickets=100)
    assert passed is False
    assert reason == "IRREVERSIBLE_ACTION"


def test_reversibility_distinct_action_bypasses() -> None:
    passed, reason = check_action_reversibility(500, 500, "DISTINCT", max_tickets=100)
    assert passed is True
    assert reason is None
