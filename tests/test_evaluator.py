"""Unit Tests for Golden Set Evaluation and TCO Report Generation.

CRM Intelligence Layer — Phase H4 Benchmark Verification.
"""

from __future__ import annotations

import pathlib
import pytest

from src.crm_intelligence.errors import EvaluationError, InvalidInputError
from src.crm_intelligence.evaluator import (
    compute_evaluation_metrics,
    generate_retrieval_report,
    generate_tco_report,
    load_golden_set,
)
from src.crm_intelligence.schemas import EvalMetricReport


def test_load_golden_set_valid():
    records = load_golden_set()
    assert len(records) >= 10
    first = records[0]
    assert "pair_id" in first
    assert "ground_truth_decision" in first
    assert "composite_score" in first


def test_load_golden_set_missing_file(tmp_path):
    missing_path = tmp_path / "non_existent.jsonl"
    with pytest.raises(EvaluationError):
        load_golden_set(missing_path)


def test_compute_evaluation_metrics():
    mock_results = [
        {
            "pair_id": "P1",
            "ground_truth_decision": "MERGE",
            "predicted_decision": "MERGE",
            "band": "AUTO_PASS",
            "confidence": 1.0,
            "latency_ms": 1.0,
            "input_tokens": 0,
            "output_tokens": 0,
        },
        {
            "pair_id": "P2",
            "ground_truth_decision": "DISTINCT",
            "predicted_decision": "DISTINCT",
            "band": "AUTO_REJECT",
            "confidence": 1.0,
            "latency_ms": 1.0,
            "input_tokens": 0,
            "output_tokens": 0,
        },
        {
            "pair_id": "P3",
            "ground_truth_decision": "MERGE",
            "predicted_decision": "MERGE",
            "band": "AMBIGUOUS",
            "confidence": 0.90,
            "latency_ms": 250.0,
            "input_tokens": 350,
            "output_tokens": 80,
        },
    ]
    report = compute_evaluation_metrics(mock_results)
    assert isinstance(report, EvalMetricReport)
    assert report.total_pairs_evaluated == 3
    assert report.overall_accuracy == 1.0
    assert report.auto_pass_precision == 1.0
    assert report.auto_reject_precision == 1.0
    assert report.brier_calibration_score < 0.15


def test_compute_evaluation_metrics_empty():
    with pytest.raises(InvalidInputError):
        compute_evaluation_metrics([])


def test_generate_tco_and_retrieval_reports(tmp_path):
    report = EvalMetricReport(
        total_pairs_evaluated=10,
        overall_accuracy=0.90,
        ambiguous_band_accuracy=0.85,
        auto_pass_precision=1.0,
        auto_reject_precision=1.0,
        brier_calibration_score=0.08,
        mean_inference_latency_ms=180.5,
        local_tco_per_100k_usd=0.0338,
        gpt4o_tco_per_100k_usd=167.50,
        claude_sonnet_tco_per_100k_usd=225.00,
        claude_haiku_tco_per_100k_usd=60.00,
    )

    tco_path = tmp_path / "tco_test.md"
    ret_path = tmp_path / "ret_test.md"

    tco_content = generate_tco_report(report, tco_path)
    ret_content = generate_retrieval_report(report, ret_path)

    assert tco_path.exists()
    assert ret_path.exists()
    assert "Total Cost of Ownership" in tco_content
    assert "Retrieval Architecture Evaluation" in ret_content
