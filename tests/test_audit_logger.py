"""Unit Tests for Stage 3 Atomic JSONL Audit & HITL Queue Writers."""

from __future__ import annotations

import json
import pathlib
import pytest
from src.crm_intelligence.audit_logger import enqueue_hitl_ticket, write_audit_log_entry
from src.crm_intelligence.schemas import AuditLogEntry, HitlQueueItem


def test_write_audit_log_entry(tmp_path: pathlib.Path) -> None:
    log_file = tmp_path / "audit.jsonl"
    entry = AuditLogEntry(
        audit_log_id="AUD-001",
        timestamp="2026-12-15T12:00:00Z",
        candidate_pair_id="PAIR-001",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        final_disposition="COMMITTED",
        action_type="MERGE",
        decision="MERGE",
        confidence=0.92,
        dominant_signal="domain",
        hitl_queue_reason=None,
        schema_passed=True,
        factuality_passed=True,
        policy_passed=True,
        reversibility_passed=True,
        model_version="llama3.2:3b",
        prompt_version="v1.0.0",
        execution_latency_ms=4,
    )
    write_audit_log_entry(entry, log_path=log_file)
    assert log_file.exists()

    with open(log_file, "r", encoding="utf-8") as fh:
        lines = [json.loads(line) for line in fh]

    assert len(lines) == 1
    assert lines[0]["audit_log_id"] == "AUD-001"
    assert lines[0]["final_disposition"] == "COMMITTED"


def test_enqueue_hitl_ticket(tmp_path: pathlib.Path) -> None:
    queue_file = tmp_path / "pending_queue.jsonl"
    item = HitlQueueItem(
        queue_id="HITL-001",
        candidate_pair_id="PAIR-002",
        queued_at="2026-12-15T12:05:00Z",
        queue_reason="POLICY_HIGH_ARR",
        source_account_id="ACC-003",
        target_account_id="ACC-004",
        recommended_decision="MERGE",
        confidence=0.95,
        rationale="High revenue merger candidate",
    )
    enqueue_hitl_ticket(item, queue_path=queue_file)
    assert queue_file.exists()

    with open(queue_file, "r", encoding="utf-8") as fh:
        lines = [json.loads(line) for line in fh]

    assert len(lines) == 1
    assert lines[0]["queue_id"] == "HITL-001"
    assert lines[0]["queue_reason"] == "POLICY_HIGH_ARR"
