"""Integration and Seam Tests for Hop 3 Governance Pipeline (SC-005).

CRM Intelligence Layer — Wave 5 Hotfix (SPEC-20261217-WAVE5-HOTFIX-REV1).
"""

from __future__ import annotations

import json
import pathlib
from unittest.mock import MagicMock
import duckdb
import pytest

from config import PROJECT_ROOT
from src.crm_intelligence import audit_logger
from src.crm_intelligence.errors import DatabaseError, InvalidInputError
from src.crm_intelligence.governance_pipeline import (
    commit_governance_actions,
    evaluate_decision_gates,
    execute_governance_pipeline,
    resolve_disposition,
)
from src.crm_intelligence.schemas import (
    AdjudicationDecision,
    StructuredAccountContext,
    ValidationResult,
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
            country VARCHAR DEFAULT 'US',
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

    conn.execute("""
        INSERT INTO accounts (account_id, name, domain, country, source_system)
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


def test_evaluate_decision_gates_clean_pass() -> None:
    """Asserts pure evaluation returns all True on compliant inputs."""
    decision = AdjudicationDecision(
        decision_id="D-1",
        candidate_pair_id="P-1",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        decision="MERGE",
        confidence=0.95,
        rationale="Match",
        referenced_entities=["ACC-001", "ACC-002"],
        dominant_signal="domain",
        model_version="llama3.2:3b",
        prompt_version="v1.0.0",
        retrieval_latency_ms=10,
        inference_latency_ms=20,
        input_tokens=100,
        output_tokens=30,
    )
    src_ctx = StructuredAccountContext(
        account_id="ACC-001",
        name="Acme",
        domain="acme.com",
        phone=None,
        billing_address=None,
        industry=None,
        source_system="Salesforce",
        billing_country="US",
        ticket_count=5,
        contact_email_domains=(),
        active_mrr_usd=1000.0,
    )
    tgt_ctx = StructuredAccountContext(
        account_id="ACC-002",
        name="Acme Corp",
        domain="acme.com",
        phone=None,
        billing_address=None,
        industry=None,
        source_system="HubSpot",
        billing_country="US",
        ticket_count=10,
        contact_email_domains=(),
        active_mrr_usd=1000.0,
    )

    val = evaluate_decision_gates(decision, src_ctx, tgt_ctx)
    assert val.schema_passed is True
    assert val.factuality_passed is True
    assert val.policy_passed is True
    assert val.reversibility_passed is True
    assert len(val.violation_details) == 0


def test_evaluate_decision_gates_null_guard() -> None:
    """Verify null guards raise InvalidInputError."""
    with pytest.raises(InvalidInputError):
        evaluate_decision_gates(None, None, None)  # type: ignore[arg-type]


def test_resolve_disposition_merge() -> None:
    """Asserts clean pass with MERGE resolves to ('COMMITTED', 'MERGE', None)."""
    decision = AdjudicationDecision(
        decision_id="D-1",
        candidate_pair_id="P-1",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        decision="MERGE",
        confidence=0.95,
        rationale="Match",
        referenced_entities=["ACC-001", "ACC-002"],
        dominant_signal="domain",
        model_version="llama3.2:3b",
        prompt_version="v1.0.0",
        retrieval_latency_ms=0,
        inference_latency_ms=0,
        input_tokens=0,
        output_tokens=0,
    )
    val = ValidationResult(
        schema_passed=True,
        factuality_passed=True,
        policy_passed=True,
        reversibility_passed=True,
        final_disposition="",
        hitl_queue_reason=None,
    )
    disp, action, reason = resolve_disposition(decision, val)
    assert disp == "COMMITTED"
    assert action == "MERGE"
    assert reason is None


def test_resolve_disposition_policy_fail() -> None:
    """Asserts policy violation resolves to HITL_QUEUED."""
    decision = AdjudicationDecision(
        decision_id="D-1",
        candidate_pair_id="P-1",
        source_account_id="ACC-001",
        target_account_id="ACC-002",
        decision="MERGE",
        confidence=0.95,
        rationale="Match",
        referenced_entities=["ACC-001", "ACC-002"],
        dominant_signal="domain",
        model_version="llama3.2:3b",
        prompt_version="v1.0.0",
        retrieval_latency_ms=0,
        inference_latency_ms=0,
        input_tokens=0,
        output_tokens=0,
    )
    val = ValidationResult(
        schema_passed=True,
        factuality_passed=True,
        policy_passed=False,
        reversibility_passed=True,
        final_disposition="",
        hitl_queue_reason=None,
        violation_details=("POLICY_CROSS_REGION",),
    )
    disp, action, reason = resolve_disposition(decision, val)
    assert disp == "HITL_QUEUED"
    assert action == "NO_OP"
    assert reason == "POLICY_CROSS_REGION"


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

    res = test_db.execute(
        "SELECT account_status, merged_into_account_id FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert res is not None
    assert res[0] == "merged"
    assert res[1] == "ACC-001"
    assert audit_file.exists()
    assert not hitl_file.exists()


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

    test_db.execute("""
        INSERT INTO subscriptions (subscription_id, account_id, plan_tier, mrr_cents, status)
        VALUES ('SUB-HIGH', 'ACC-001', 'enterprise', 2500000, 'active');
    """)

    entries = execute_governance_pipeline(test_db)
    assert len(entries) == 1
    assert entries[0].final_disposition == "HITL_QUEUED"
    assert entries[0].hitl_queue_reason == "POLICY_HIGH_ARR"
    assert entries[0].action_type == "NO_OP"

    row = test_db.execute(
        "SELECT account_status FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert row is not None
    assert row[0] == "active"
    assert hitl_file.exists()


def test_governance_pipeline_prevents_merge_chains_in_batch(
    test_db: duckdb.DuckDBPyConnection,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Submitting overlapping pairs (A,B) and (B,C) in one batch must prevent merge chains (Criterion 6)."""
    audit_file = tmp_path / "audit.jsonl"
    hitl_file = tmp_path / "pending_queue.jsonl"
    monkeypatch.setattr(audit_logger, "AUDIT_LOG_PATH", audit_file)
    monkeypatch.setattr(audit_logger, "HITL_QUEUE_PATH", hitl_file)

    # Seed third account and second overlapping decision (ACC-002 -> ACC-003)
    test_db.execute("""
        INSERT INTO accounts (account_id, name, domain, country, source_system)
        VALUES ('ACC-003', 'Acme Ltd', 'acme.com', 'US', 'Billing');

        INSERT INTO candidate_pairs (pair_id, source_account_id, target_account_id, block_type, composite_score)
        VALUES ('PAIR-002', 'ACC-002', 'ACC-003', 'phonetic_domain', 0.92);

        INSERT INTO adjudication_decisions (
            decision_id, candidate_pair_id, source_account_id, target_account_id,
            decision, confidence, rationale, referenced_entities, dominant_signal,
            model_version, prompt_version, retrieval_latency_ms, inference_latency_ms,
            input_tokens, output_tokens
        ) VALUES (
            'DEC-002', 'PAIR-002', 'ACC-002', 'ACC-003',
            'MERGE', 0.91, 'Overlap with second account',
            '["ACC-002", "ACC-003"]', 'domain', 'llama3.2:3b', 'v1.0.0', 10, 45, 120, 45
        );
    """)

    entries = execute_governance_pipeline(test_db)
    assert len(entries) == 2

    # First merge (ACC-001 <- ACC-002) commits cleanly
    assert entries[0].candidate_pair_id == "PAIR-001"
    assert entries[0].final_disposition == "COMMITTED"
    assert entries[0].action_type == "MERGE"

    # Second merge (ACC-002 <- ACC-003) is blocked because ACC-002 is now merged
    assert entries[1].candidate_pair_id == "PAIR-002"
    assert entries[1].final_disposition == "HITL_QUEUED"
    assert entries[1].action_type == "NO_OP"
    assert entries[1].hitl_queue_reason == "LIFECYCLE_CONFLICT"

    # Verify DB state: ACC-003 remains ACTIVE and is NOT merged into ACC-002
    acc2 = test_db.execute("SELECT account_status, merged_into_account_id FROM accounts WHERE account_id = 'ACC-002';").fetchone()
    assert acc2 == ("merged", "ACC-001")

    acc3 = test_db.execute("SELECT account_status, merged_into_account_id FROM accounts WHERE account_id = 'ACC-003';").fetchone()
    assert acc3 == ("active", None)


class _FaultInjectingConnection:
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


def test_commit_governance_actions_rollback_suppresses_audit_write(
    test_db: duckdb.DuckDBPyConnection,
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verifies that DB failure rolls back and writes zero audit rows (DEF-006)."""
    audit_file = tmp_path / "audit.jsonl"
    hitl_file = tmp_path / "pending_queue.jsonl"
    monkeypatch.setattr(audit_logger, "AUDIT_LOG_PATH", audit_file)
    monkeypatch.setattr(audit_logger, "HITL_QUEUE_PATH", hitl_file)

    faulty = _FaultInjectingConnection(test_db)
    connection = MagicMock(spec=duckdb.DuckDBPyConnection, wraps=faulty)

    with pytest.raises(DatabaseError, match="Database soft-merge failed"):
        execute_governance_pipeline(connection)

    assert faulty.fault_triggered

    row = test_db.execute(
        "SELECT account_status FROM accounts WHERE account_id = 'ACC-002';"
    ).fetchone()
    assert row == ("active",)

    assert not audit_file.exists() or audit_file.stat().st_size == 0


def test_governance_fixture_execution_parity(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify governance pipeline logic parity against FIX-GOV-001 snapshot fixtures."""
    fixture_path = PROJECT_ROOT / "tests" / "fixtures" / "governance_execution_fixture.json"
    assert fixture_path.exists(), "Missing governance_execution_fixture.json"

    with open(fixture_path, "r", encoding="utf-8") as fh:
        fixtures = json.load(fh)

    assert len(fixtures) >= 5, "IFC-004 requires >= 5 fixture records"

    for fix in fixtures:
        stage = fix["stage"]
        inp = fix["input"]
        exp = fix["expected_output"]

        if stage == "governance_evaluation":
            decision = AdjudicationDecision(
                decision_id="D-FIX",
                candidate_pair_id="P-FIX",
                source_account_id=inp["referenced_entities"][0],
                target_account_id="ACC-002",
                decision=inp["decision"],
                confidence=inp["confidence"],
                rationale="Fixture test",
                referenced_entities=inp["referenced_entities"],
                dominant_signal="domain",
                model_version="llama3.2:3b",
                prompt_version="v1.0.0",
                retrieval_latency_ms=0,
                inference_latency_ms=0,
                input_tokens=0,
                output_tokens=0,
            )
            src_ctx = StructuredAccountContext(
                account_id="ACC-001",
                name="A1",
                domain="a.com",
                phone=None,
                billing_address=None,
                industry=None,
                source_system="Salesforce",
                billing_country=inp["source_country"],
                ticket_count=inp["source_tickets"],
                contact_email_domains=(),
                active_mrr_usd=1000.0,
            )
            tgt_ctx = StructuredAccountContext(
                account_id="ACC-002",
                name="A2",
                domain="a.com",
                phone=None,
                billing_address=None,
                industry=None,
                source_system="HubSpot",
                billing_country=inp["target_country"],
                ticket_count=inp["target_tickets"],
                contact_email_domains=(),
                active_mrr_usd=1000.0,
            )
            val = evaluate_decision_gates(decision, src_ctx, tgt_ctx)
            if "factuality_passed" in exp:
                assert val.factuality_passed == exp["factuality_passed"]
            if "policy_passed" in exp:
                assert val.policy_passed == exp["policy_passed"]
            disp, action, reason = resolve_disposition(decision, val)
            assert disp == exp["final_disposition"]
            assert action == exp["action_type"]
            if "hitl_queue_reason" in exp:
                assert reason == exp["hitl_queue_reason"]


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
        "evaluate_decision_gates",
        "resolve_disposition",
        "commit_governance_actions",
        "execute_governance_pipeline",
    ]
    for sym in expected_symbols:
        assert hasattr(pkg, sym)
        assert sym in pkg.__all__
