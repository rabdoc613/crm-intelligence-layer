"""Unit and Seam Tests for End-to-End Orchestrator and Confidence Cascade.

CRM Intelligence Layer — Phase H4 Seam Verification.
"""

from __future__ import annotations

import json
import pathlib
import pytest
import duckdb

import config
from src.crm_intelligence.db import init_schema
from src.crm_intelligence.errors import InvalidInputError
from src.crm_intelligence.orchestrator import (
    classify_confidence_band,
    run_full_pipeline,
)
from src.crm_intelligence.schemas import CandidatePair, PipelineRunSummary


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


def test_orchestrator_dry_run_zero_mutation(monkeypatch):
    test_conn = duckdb.connect(":memory:")
    # Initialize base schema, candidate schema, and adjudication schema for foreign keys
    init_schema(test_conn)
    if config.CANDIDATE_SQL_PATH.exists():
        with open(config.CANDIDATE_SQL_PATH, "r", encoding="utf-8") as f:
            test_conn.execute(f.read())
    if config.ADJUDICATION_SQL_PATH.exists():
        with open(config.ADJUDICATION_SQL_PATH, "r", encoding="utf-8") as f:
            test_conn.execute(f.read())

    def mock_generate_candidates(*args, **kwargs):
        return [
            CandidatePair(
                pair_id="PAIR-TEST-001",
                source_account_id="ACC-001",
                target_account_id="ACC-002",
                composite_score=0.98,
                exact_domain_match=True,
            ),
            CandidatePair(
                pair_id="PAIR-TEST-002",
                source_account_id="ACC-003",
                target_account_id="ACC-004",
                composite_score=0.20,
            ),
        ]

    monkeypatch.setattr(
        "src.crm_intelligence.orchestrator.generate_candidate_pairs",
        mock_generate_candidates,
    )

    summary = run_full_pipeline(duckdb_conn=test_conn, dry_run=True)
    assert isinstance(summary, PipelineRunSummary)
    assert summary.total_candidates_discovered == 2
    assert summary.auto_pass_bypassed == 1
    assert summary.auto_reject_bypassed == 1
    assert summary.audit_entries_written == 0
