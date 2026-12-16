"""Integration and Seam Tests for Hop 3 Governance Pipeline (SC-005)."""

from __future__ import annotations

import pathlib
from unittest.mock import MagicMock

import duckdb
import pytest
from src.crm_intelligence import audit_logger
from src.crm_intelligence.governance_pipeline import execute_governance_pipeline
from src.crm_intelligence import (
    verify_entity_provenance,
    evaluate_policy_rules,
    check_action_reversibility,
    write_audit_log_entry,
    enqueue_hitl_ticket,
)


@pytest.fixture
def test_db() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    conn.execute("""
        CREATE TABLE accounts (
            account_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            domain VARCHAR,
            phone VARCHAR,
            billing_address VARCHAR,
            industry VARCHAR,
            source_system VARCHAR DEFAULT 'crm_test',
            billing_country VARCHAR DEFAULT 'US',
            account_status VARCHAR DEFAULT 'active',
            merged_into_account_id VARCHAR,
            merged_at TIMESTAMP,
            merged_audit_log_id VARCHAR,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes TEXT
        );

        CREATE TABLE tickets (
            ticket_id VARCHAR PRIMARY KEY,
            account_id VARCHAR,
            contact_email VARCHAR,
            subject VARCHAR,
            body TEXT,
            status VARCHAR,
            priority VARCHAR,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            closed_at TIMESTAMP
        );

        CREATE TABLE subscriptions (
            subscription_id VARCHAR PRIMARY KEY,
            account_id VARCHAR,
            plan_tier VARCHAR,
            mrr_cents BIGINT,
            start_date DATE,
            end_date DATE,
            status VARCHAR
        );

        CREATE TABLE candidate_pairs (
            pair_id VARCHAR PRIMARY KEY,
            source_account_id VARCHAR,
            target_account_id VARCHAR,
            block_type VARCHAR,
            composite_score DOUBLE,
            name_similarity DOUBLE,
            address_similarity DOUBLE,
            exact_domain_match BOOLEAN,
            exact_phone_match BOOLEAN,
            rule_id VARCHAR,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE adjudication_decisions (
            decision_id VARCHAR PRIMARY KEY,
            candidate_pair_id VARCHAR,
            source_account_id VARCHAR,
            target_account_id VARCHAR,
            decision VARCHAR,
            confidence DOUBLE,
            rationale VARCHAR,
            referenced_entities VARCHAR,
            dominant_signal VARCHAR,
            model_version VARCHAR,
            prompt_version VARCHAR,
            retrieval_latency_ms INTEGER,
            inference_latency_ms INTEGER,
            input_tokens INTEGER,
            output_tokens INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # Seed test accounts aligned with fetch_structured_context expectations
    conn.execute("""
        INSERT INTO accounts (account_id, name, domain, billing_country, source_system)
        VALUES ('ACC-001', 'Acme Corp', 'acme.com', 'US', 'Salesforce'),
               ('ACC-002', 'Acme Inc', 'acme.com', 'US', 'HubSpot');

        INSERT INTO candidate_pairs (pair_id, source_account_id, target_account_id, block_type, composite_score)
        VALUES ('PAIR-001', 'ACC-001', 'ACC-002', 'phonetic_domain', 0.95);

        INSERT INTO adjudication_decisions (
            decision_id, candidate_pair_id, source_account_id, target_account_id,
            decision, confidence, rationale, referenced_entities, dominant_signal,
            model_version, prompt_version, retrieval_latency_ms, inference_latency_ms,
            input_tokens, output_tokens
        ) VALUES (
            'DEC-001', 'PAIR-001', 'ACC-001', 'ACC-002',
            'MERGE', 0.94, 'Identical domain and company name',
            '["ACC-001", "ACC-002"]', 'domain', 'llama3.2:3b', 'v1.0.0', 10, 45, 120, 45
        );
    """)
    return conn


def test_governance_pipeline_atomic_soft_merge(
    test_db: duckdb.DuckDBPyConnection,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    audit_file = tmp_path / "audit.jsonl"
    hitl_file = tmp_path / "pending_queue.jsonl"
    monkeypatch.setattr(audit_logger, "AUDIT_LOG_PATH", audit_file)
    monkeypatch.setattr(audit_logger, "HITL_QUEUE_PATH", hitl_file)
    entries = execute_governance_pipeline(test_db)
    assert len(entries) == 1
    assert entries[0].final_disposition == "COMMITTED"
    assert entries[0].action_type == "MERGE"

    # Verify soft-merge updated in DuckDB
    res = test_db.execute(
        "SELECT account_status, merged_into_account_id FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert res is not None
    assert res[0] == "merged"
    assert res[1] == "ACC-001"
    assert audit_file.exists()
    assert not hitl_file.exists()


def test_reexport_resolution_hop3() -> None:
    import src.crm_intelligence as pkg

    expected_symbols = [
        "GovernanceError",
        "FactualityError",
        "PolicyViolationError",
        "ValidationResult",
        "AuditLogEntry",
        "HitlQueueItem",
        "verify_entity_provenance",
        "evaluate_policy_rules",
        "check_action_reversibility",
        "write_audit_log_entry",
        "enqueue_hitl_ticket",
        "execute_governance_pipeline",
    ]
    for sym in expected_symbols:
        assert hasattr(pkg, sym)
        assert sym in pkg.__all__

class _FaultInjectingConnection:
    """Delegating proxy that raises on the soft-merge UPDATE.

    DuckDB connection attributes are read-only, so monkeypatch cannot patch them.
    """

    def __init__(self, real: duckdb.DuckDBPyConnection) -> None:
        self._real = real
        self.fault_triggered = False

    def execute(self, query, *args, **kwargs):
        normalized = " ".join(str(query).split()).upper()
        if "UPDATE ACCOUNTS" in normalized:
            self.fault_triggered = True
            raise duckdb.Error("Injected fault: soft-merge UPDATE failed")
        return self._real.execute(query, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_governance_pipeline_rollback_on_fault(
    test_db: duckdb.DuckDBPyConnection,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed soft-merge UPDATE must leave no merged account and no COMMITTED audit row."""
    monkeypatch.setattr(audit_logger, "AUDIT_LOG_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(audit_logger, "HITL_QUEUE_PATH", tmp_path / "pending_queue.jsonl")

    faulty = _FaultInjectingConnection(test_db)
    connection = MagicMock(spec=duckdb.DuckDBPyConnection, wraps=faulty)
    try:
        execute_governance_pipeline(connection)
    except Exception:
        pass  # Raising and containing the fault are both acceptable; the invariant below is not.

    assert faulty.fault_triggered, "fault never fired; pipeline UPDATE SQL did not match"

    row = test_db.execute(
        "SELECT account_status, merged_into_account_id FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert row == ("active", None)

    committed_row = test_db.execute(
        "SELECT COUNT(*) FROM governance_audit_log WHERE final_disposition = 'COMMITTED';"
    ).fetchone()
    assert committed_row is not None
    assert committed_row[0] == 0


def test_governance_fixture_parity(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify governance pipeline logic parity against IFC-004 snapshot fixtures."""
    import json
    from config import PROJECT_ROOT

    fixture_path = PROJECT_ROOT / "tests" / "fixtures" / "governance_snapshot.json"
    assert fixture_path.exists(), "Missing governance_snapshot.json fixture"

    with open(fixture_path, "r", encoding="utf-8") as fh:
        fixtures = json.load(fh)

    assert len(fixtures) >= 5, "IFC-004 requires >= 5 fixture records"

    for fix in fixtures:
        inp = fix["input"]
        exp = fix["expected_output"]

        valid_ids = {"ACC-001", "ACC-002", "ACC-003", "ACC-004", "ACC-005", "ACC-006", "ACC-007", "ACC-008", "ACC-009", "ACC-010"}
        fact_passed, _ = verify_entity_provenance(inp["referenced_entities"], valid_ids)
        assert fact_passed == exp["factuality_passed"]


def test_governance_pipeline_hitl_queued_on_policy(
    test_db: duckdb.DuckDBPyConnection,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A high-ARR decision routes to HITL queue without modifying account status."""
    audit_file = tmp_path / "audit.jsonl"
    hitl_file = tmp_path / "pending_queue.jsonl"
    monkeypatch.setattr(audit_logger, "AUDIT_LOG_PATH", audit_file)
    monkeypatch.setattr(audit_logger, "HITL_QUEUE_PATH", hitl_file)

    # Insert high-MRR subscription so ARR exceeds $250k ceiling
    test_db.execute("""
        INSERT INTO subscriptions (subscription_id, account_id, plan_tier, mrr_cents, status)
        VALUES ('SUB-HIGH', 'ACC-001', 'enterprise', 2500000, 'active');
    """)

    entries = execute_governance_pipeline(test_db)
    assert len(entries) == 1
    assert entries[0].final_disposition == "HITL_QUEUED"
    assert entries[0].hitl_queue_reason == "POLICY_HIGH_ARR"
    assert entries[0].action_type == "NO_OP"

    # Verify account was NOT merged
    row = test_db.execute(
        "SELECT account_status FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert row is not None
    assert row[0] == "active"
    assert hitl_file.exists()


def test_governance_pipeline_distinct_decision(
    test_db: duckdb.DuckDBPyConnection,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A DISTINCT decision commits cleanly with action_type='DISTINCT' and no soft-merge."""
    audit_file = tmp_path / "audit.jsonl"
    hitl_file = tmp_path / "pending_queue.jsonl"
    monkeypatch.setattr(audit_logger, "AUDIT_LOG_PATH", audit_file)
    monkeypatch.setattr(audit_logger, "HITL_QUEUE_PATH", hitl_file)

    test_db.execute("UPDATE adjudication_decisions SET decision = 'DISTINCT', dominant_signal = 'name' WHERE decision_id = 'DEC-001';")

    entries = execute_governance_pipeline(test_db)
    assert len(entries) == 1
    assert entries[0].final_disposition == "COMMITTED"
    assert entries[0].action_type == "DISTINCT"

    row = test_db.execute(
        "SELECT account_status FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert row is not None
    assert row[0] == "active"
