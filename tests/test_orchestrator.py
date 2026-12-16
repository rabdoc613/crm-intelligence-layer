"""Unit and Real-Callee Seam Tests for End-to-End Orchestrator.

CRM Intelligence Layer — Phase H4 Seam Execution Gate (SEG-01).
"""

from __future__ import annotations

import json
import pathlib
import pytest
import duckdb

import config
from src.crm_intelligence.db import init_schema
from src.crm_intelligence.errors import InvalidInputError, OrchestrationError
from src.crm_intelligence.orchestrator import (
    _create_synthetic_bypass_decision,
    _persist_decision,
    classify_confidence_band,
    run_full_pipeline,
)
from src.crm_intelligence.schemas import (
    AdjudicationDecision,
    AuditLogEntry,
    CandidatePair,
    PipelineRunSummary,
)


def _init_complete_test_db(conn: duckdb.DuckDBPyConnection) -> None:
    """Initialize all DDL schemas (accounts, candidate_pairs, adjudication, governance) in DuckDB."""
    init_schema(conn)
    for sql_path in [
        config.CANDIDATE_SQL_PATH,
        config.ADJUDICATION_SQL_PATH,
        config.GOVERNANCE_SQL_PATH,
    ]:
        if sql_path.exists():
            with open(sql_path, "r", encoding="utf-8") as f:
                conn.execute(f.read())


def test_classify_confidence_band_pass():
    assert classify_confidence_band(0.95) == "AUTO_PASS"
    assert classify_confidence_band(0.99) == "AUTO_PASS"
    assert classify_confidence_band(1.0) == "AUTO_PASS"


def test_classify_confidence_band_reject():
    assert classify_confidence_band(0.40) == "AUTO_REJECT"
    assert classify_confidence_band(0.25) == "AUTO_REJECT"
    assert classify_confidence_band(0.0) == "AUTO_REJECT"


def test_classify_confidence_band_ambiguous():
    assert classify_confidence_band(0.41) == "AMBIGUOUS"
    assert classify_confidence_band(0.75) == "AMBIGUOUS"
    assert classify_confidence_band(0.94) == "AMBIGUOUS"


def test_classify_confidence_band_invalid_bounds():
    with pytest.raises(InvalidInputError):
        classify_confidence_band(-0.01)
    with pytest.raises(InvalidInputError):
        classify_confidence_band(1.05)


def test_orchestration_fixture_parity():
    fixture_path = config.PROJECT_ROOT / "tests" / "fixtures" / "orchestration_snapshot.json"
    assert fixture_path.exists()
    with open(fixture_path, "r", encoding="utf-8") as f:
        fixtures = json.load(f)

    assert len(fixtures) >= 5
    for fix in fixtures:
        score = fix["input"]["composite_score"]
        expected_band = fix["expected_output"]["confidence_band"]
        assert classify_confidence_band(score) == expected_band


def test_create_synthetic_bypass_decision_invalid_band():
    pair = CandidatePair(
        pair_id="PAIR-INV",
        source_account_id="ACC-1",
        target_account_id="ACC-2",
        composite_score=0.5,
    )
    with pytest.raises(InvalidInputError) as exc_info:
        _create_synthetic_bypass_decision(pair, "UNKNOWN_BAND")
    assert "Cannot generate bypass decision for band" in str(exc_info.value)


def test_persist_decision_direct():
    test_conn = duckdb.connect(":memory:")
    _init_complete_test_db(test_conn)

    test_conn.execute(
        """
        INSERT INTO accounts (account_id, name, source_system)
        VALUES ('ACC-1', 'Account 1', 'test'), ('ACC-2', 'Account 2', 'test')
        """
    )
    test_conn.execute(
        """
        INSERT INTO candidate_pairs (pair_id, source_account_id, target_account_id, block_type, name_similarity, address_similarity, exact_domain_match, exact_phone_match, composite_score)
        VALUES ('PAIR-001', 'ACC-1', 'ACC-2', 'domain', 0.9, 0.8, true, false, 0.95)
        """
    )

    decision = AdjudicationDecision(
        decision_id="DEC-001",
        candidate_pair_id="PAIR-001",
        source_account_id="ACC-1",
        target_account_id="ACC-2",
        decision="MERGE",
        confidence=0.98,
        rationale="Exact match test",
        referenced_entities=("ACC-1", "ACC-2"),
        dominant_signal="domain",
        model_version="test-v1",
        prompt_version="test-v1",
        retrieval_latency_ms=10,
        inference_latency_ms=100,
        input_tokens=200,
        output_tokens=50,
    )
    _persist_decision(test_conn, decision)

    row = test_conn.execute("SELECT COUNT(*) FROM adjudication_decisions").fetchone()
    assert row is not None
    assert row[0] == 1


def test_orchestrator_zero_candidates():
    test_conn = duckdb.connect(":memory:")
    _init_complete_test_db(test_conn)

    summary = run_full_pipeline(duckdb_conn=test_conn, dry_run=True)
    assert isinstance(summary, PipelineRunSummary)
    assert summary.total_candidates_discovered == 0
    assert summary.total_committed == 0


def test_orchestrator_ambiguous_dispatch_and_governance_dispositions(monkeypatch):
    """Test full pipeline with AUTO_PASS, AUTO_REJECT, and AMBIGUOUS pairs covering all governance tallies."""
    test_conn = duckdb.connect(":memory:")
    _init_complete_test_db(test_conn)

    # Mock candidate generator returning 3 distinct pairs across all 3 bands
    mock_pairs = [
        CandidatePair(
            pair_id="PAIR-PASS",
            source_account_id="ACC-1",
            target_account_id="ACC-2",
            composite_score=0.99,
            exact_domain_match=True,
        ),
        CandidatePair(
            pair_id="PAIR-REJECT",
            source_account_id="ACC-3",
            target_account_id="ACC-4",
            composite_score=0.20,
            exact_domain_match=False,
        ),
        CandidatePair(
            pair_id="PAIR-AMBIG",
            source_account_id="ACC-5",
            target_account_id="ACC-6",
            composite_score=0.70,
            exact_domain_match=False,
        ),
    ]

    test_conn.executemany(
        "INSERT INTO accounts (account_id, name, source_system) VALUES (?, ?, 'test')",
        [(f"ACC-{i}", f"Account {i}") for i in range(1, 7)],
    )
    test_conn.executemany(
        """
        INSERT INTO candidate_pairs (
            pair_id, source_account_id, target_account_id, block_type,
            name_similarity, address_similarity, exact_domain_match,
            exact_phone_match, composite_score
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                pair.pair_id,
                pair.source_account_id,
                pair.target_account_id,
                pair.block_type,
                pair.name_similarity,
                pair.address_similarity,
                pair.exact_domain_match,
                pair.exact_phone_match,
                pair.composite_score,
            )
            for pair in mock_pairs
        ],
    )

    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.generate_candidate_pairs",
        lambda *args, **kwargs: mock_pairs,
    )
    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.initialize_vector_store",
        lambda: None,
    )
    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.populate_vector_store",
        lambda *args, **kwargs: None,
    )

    # Mock hybrid context assembly and LLM adjudication
    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.assemble_hybrid_context",
        lambda **kwargs: None,
    )
    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.adjudicate_candidate_pair",
        lambda payload: AdjudicationDecision(
            decision_id="DEC-AMBIG-001",
            candidate_pair_id="PAIR-AMBIG",
            source_account_id="ACC-5",
            target_account_id="ACC-6",
            decision="MERGE",
            confidence=0.85,
            rationale="Ambiguous resolution test",
            referenced_entities=("ACC-5", "ACC-6"),
            dominant_signal="name",
            model_version="test-v1",
            prompt_version="test-v1",
            retrieval_latency_ms=10,
            inference_latency_ms=150,
            input_tokens=300,
            output_tokens=60,
        ),
    )

    # Mock governance pipeline returning tallies for COMMITTED, HITL_QUEUED, and REJECTED_VALIDATION
    mock_audit_entries = [
        AuditLogEntry(
            audit_log_id="AUD-1",
            timestamp="2026-12-16T00:00:00Z",
            candidate_pair_id="PAIR-PASS",
            source_account_id="ACC-1",
            target_account_id="ACC-2",
            final_disposition="COMMITTED",
            action_type="MERGE",
            decision="MERGE",
            confidence=1.0,
            dominant_signal="domain",
            hitl_queue_reason=None,
            schema_passed=True,
            factuality_passed=True,
            policy_passed=True,
            reversibility_passed=True,
            model_version="cascade-bypass-v1",
            prompt_version="cascade-bypass-v1",
        ),
        AuditLogEntry(
            audit_log_id="AUD-2",
            timestamp="2026-12-16T00:00:00Z",
            candidate_pair_id="PAIR-AMBIG",
            source_account_id="ACC-5",
            target_account_id="ACC-6",
            final_disposition="HITL_QUEUED",
            action_type="NO_OP",
            decision="MERGE",
            confidence=0.85,
            dominant_signal="name",
            hitl_queue_reason="Policy high ARR",
            schema_passed=True,
            factuality_passed=True,
            policy_passed=False,
            reversibility_passed=True,
            model_version="test-v1",
            prompt_version="test-v1",
        ),
        AuditLogEntry(
            audit_log_id="AUD-3",
            timestamp="2026-12-16T00:00:00Z",
            candidate_pair_id="PAIR-REJECT",
            source_account_id="ACC-3",
            target_account_id="ACC-4",
            final_disposition="REJECTED_VALIDATION",
            action_type="NO_OP",
            decision="DISTINCT",
            confidence=1.0,
            dominant_signal="domain",
            hitl_queue_reason=None,
            schema_passed=False,
            factuality_passed=True,
            policy_passed=True,
            reversibility_passed=True,
            model_version="cascade-bypass-v1",
            prompt_version="cascade-bypass-v1",
        ),
    ]

    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.execute_governance_pipeline",
        lambda *args, **kwargs: mock_audit_entries,
    )

    summary = run_full_pipeline(duckdb_conn=test_conn, dry_run=False)

    assert isinstance(summary, PipelineRunSummary)
    assert summary.total_candidates_discovered == 3
    assert summary.auto_pass_bypassed == 1
    assert summary.auto_reject_bypassed == 1
    assert summary.ambiguous_adjudicated == 1
    assert summary.total_committed == 1
    assert summary.total_hitl_queued == 1
    assert summary.total_rejected_validation == 1
    assert summary.audit_entries_written == 3
    stored = test_conn.execute(
        "SELECT candidate_pair_id FROM adjudication_decisions ORDER BY candidate_pair_id"
    ).fetchall()
    assert stored == [("PAIR-AMBIG",), ("PAIR-PASS",), ("PAIR-REJECT",)]


def test_orchestrator_exception_wrapping(monkeypatch):
    test_conn = duckdb.connect(":memory:")

    def mock_broken_generate(*args, **kwargs):
        raise RuntimeError("Simulated unhandled pipeline crash")

    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.generate_candidate_pairs",
        mock_broken_generate,
    )

    with pytest.raises(OrchestrationError) as exc_info:
        run_full_pipeline(duckdb_conn=test_conn)
    assert "Pipeline orchestration execution failed" in str(exc_info.value)
