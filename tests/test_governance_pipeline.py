"""Integration and Seam Tests for Hop 3 Governance Pipeline (SC-005)."""

from __future__ import annotations

import pathlib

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
