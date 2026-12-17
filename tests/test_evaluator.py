"""Unit Tests for Golden Set Evaluation Engine.

CRM Intelligence Layer — Phase H5.
"""

from __future__ import annotations

import pathlib
import pytest

import config
from src.crm_intelligence.errors import EvaluationError, InvalidInputError
from src.crm_intelligence.evaluator import (
    compute_evaluation_metrics,
    generate_retrieval_report,
    generate_tco_report,
    load_golden_set,
)
from src.crm_intelligence.schemas import EvalMetricReport, GoldenSetRecord


def test_load_golden_set_valid():
    """Verify clean loading of golden set and dataclass field access."""
    records = load_golden_set()
    assert len(records) == 50
    first = records[0]
    assert isinstance(first, GoldenSetRecord)
    assert first.candidate_pair_id != ""
    assert first.ground_truth_decision in {"MERGE", "DISTINCT", "NEEDS_HUMAN"}


def test_load_golden_set_missing_file(tmp_path: pathlib.Path):
    """Verify EvaluationError raised on missing golden set path."""
    missing_path = tmp_path / "nonexistent.jsonl"
    with pytest.raises(EvaluationError, match="Golden set file not found"):
        load_golden_set(missing_path)


def test_compute_evaluation_metrics():
    """Verify evaluation metric calculations and TCO extrapolation."""
    mock_results = [
        {
            "pair_id": "P1",
            "ground_truth_decision": "MERGE",
            "predicted_decision": "MERGE",
            "band": "AUTO_PASS",
            "confidence": 1.0,
            "latency_ms": 10.0,
            "input_tokens": 100,
            "output_tokens": 20,
        },
        {
            "pair_id": "P2",
            "ground_truth_decision": "DISTINCT",
            "predicted_decision": "DISTINCT",
            "band": "AUTO_REJECT",
            "confidence": 1.0,
            "latency_ms": 10.0,
            "input_tokens": 100,
            "output_tokens": 20,
        },
        {
            "pair_id": "P3",
            "ground_truth_decision": "MERGE",
            "predicted_decision": "MERGE",
            "band": "AMBIGUOUS",
            "confidence": 0.90,
            "latency_ms": 1200.0,
            "input_tokens": 400,
            "output_tokens": 80,
        },
    ]

    report = compute_evaluation_metrics(mock_results)
    assert isinstance(report, EvalMetricReport)
    assert report.total_pairs_evaluated == 3
    assert report.overall_accuracy == 1.0
    assert report.ambiguous_band_accuracy == 1.0
    assert report.auto_pass_precision == 1.0
    assert report.auto_reject_precision == 1.0
    assert report.brier_calibration_score < 0.15
    assert report.gpt4o_tco_per_100k_usd > 0.0


def test_compute_evaluation_metrics_empty():
    """Verify InvalidInputError on empty results."""
    with pytest.raises(InvalidInputError, match="cannot be empty"):
        compute_evaluation_metrics([])


def test_generate_tco_and_retrieval_reports(tmp_path: pathlib.Path):
    """Verify markdown report generation to disk."""
    report = EvalMetricReport(
        total_pairs_evaluated=50,
        overall_accuracy=0.92,
        ambiguous_band_accuracy=0.88,
        auto_pass_precision=1.0,
        auto_reject_precision=1.0,
        brier_calibration_score=0.045,
        mean_inference_latency_ms=1150.0,
        local_tco_per_100k_usd=0.2156,
        gpt4o_tco_per_100k_usd=95.20,
        claude_sonnet_tco_per_100k_usd=132.50,
        claude_haiku_tco_per_100k_usd=34.80,
    )

    tco_path = tmp_path / "tco_report.md"
    retrieval_path = tmp_path / "retrieval_report.md"

    tco_content = generate_tco_report(report, output_path=tco_path)
    retrieval_content = generate_retrieval_report(report, output_path=retrieval_path)

    assert tco_path.exists()
    assert retrieval_path.exists()
    assert "Total Cost of Ownership (TCO)" in tco_content
    assert "Retrieval Architecture Evaluation" in retrieval_content
