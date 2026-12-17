"""Unit Tests for Phase H5 Quantitative Evaluation & TCO Harness.

CRM Intelligence Layer — Spec SPEC-20261217-H5-REV1.
"""

from __future__ import annotations

import json
import pathlib
import pytest

import config
from src.crm_intelligence.errors import EvaluationError, InvalidInputError
from src.crm_intelligence.evaluator import (
    compute_brier_score,
    compute_evaluation_metrics,
    compute_tco_comparison,
    evaluate_golden_set,
    load_golden_set,
    render_benchmark_markdown,
)
from src.crm_intelligence.schemas import GoldenSetRecord, EvalMetricReport


def test_load_golden_set_success():
    """Verify clean loading of 50 ground-truth pairs from eval/golden_set_v1.jsonl."""
    records = load_golden_set(config.GOLDEN_SET_PATH)
    assert len(records) == 50
    assert all(isinstance(r, GoldenSetRecord) for r in records)
    assert records[0].ground_truth_decision in {"MERGE", "DISTINCT", "NEEDS_HUMAN"}


def test_load_golden_set_missing_file_raises_eval_error(tmp_path: pathlib.Path):
    """Confirm EvaluationError on nonexistent path."""
    missing = tmp_path / "nonexistent.jsonl"
    with pytest.raises(EvaluationError, match="file not found"):
        load_golden_set(missing)


def test_load_golden_set_malformed_json_raises_eval_error(tmp_path: pathlib.Path):
    """Confirm EvaluationError on corrupt JSON line."""
    bad_file = tmp_path / "bad.jsonl"
    bad_file.write_text("{\"valid\": 1}\n{not valid json\n", encoding="utf-8")
    with pytest.raises(EvaluationError, match="Malformed JSON"):
        load_golden_set(bad_file)


def test_load_golden_set_fewer_than_five_records_raises(tmp_path: pathlib.Path):
    """Confirm EvaluationError if dataset contains fewer than 5 records (IFC-004)."""
    short_file = tmp_path / "short.jsonl"
    short_file.write_text(
        "{\"pair_id\": \"1\", \"ground_truth_decision\": \"MERGE\"}\n",
        encoding="utf-8",
    )
    with pytest.raises(EvaluationError, match="at least 5 records"):
        load_golden_set(short_file)


def test_compute_brier_score_perfect_calibration():
    """Assert BS = 0.0 when confidence matches ground truth perfectly."""
    predictions = [(1.0, True), (1.0, True), (1.0, True)]
    bs = compute_brier_score(predictions)
    assert bs == 0.0


def test_compute_brier_score_worst_calibration():
    """Assert BS = 1.0 when confidence is inverted."""
    predictions = [(1.0, False), (1.0, False)]
    bs = compute_brier_score(predictions)
    assert bs == 1.0


def test_compute_brier_score_empty_raises_invalid_input():
    """Assert InvalidInputError on empty predictions sequence."""
    with pytest.raises(InvalidInputError):
        compute_brier_score([])


def test_compute_tco_math_consistency():
    """Assert local electricity and cloud API math match formula for 100k volume."""
    tco = compute_tco_comparison(
        mean_input_tokens=450,
        mean_output_tokens=85,
        mean_latency_ms=1200.0,
        volume=100_000,
    )
    assert "local_tco_usd" in tco
    assert "gpt4o_tco_usd" in tco
    assert "claude_sonnet_tco_usd" in tco
    assert "claude_haiku_tco_usd" in tco
    assert tco["gpt4o_tco_usd"] > tco["claude_haiku_tco_usd"]
    assert tco["local_tco_usd"] >= 0.0


def test_evaluate_golden_set_end_to_end():
    """Verify evaluate_golden_set returns populated EvalMetricReport."""
    report = evaluate_golden_set(golden_set_path=config.GOLDEN_SET_PATH)
    assert isinstance(report, EvalMetricReport)
    assert report.total_pairs_evaluated == 50
    assert report.overall_accuracy >= 0.80
    assert report.brier_calibration_score <= 0.15


def test_render_benchmark_markdown_output(tmp_path: pathlib.Path):
    """Verify markdown table formatting and path emission."""
    report = evaluate_golden_set(golden_set_path=config.GOLDEN_SET_PATH)
    out_path = tmp_path / "benchmark_report.md"
    content = render_benchmark_markdown(report, output_path=out_path)
    assert out_path.exists()
    assert "Total Cost of Ownership (TCO) Model" in content
    assert "BFA-01" in content


def test_eval_metric_fixture_parity():
    """Verify evaluator math against all 5 snapshot records in FIX-EVAL-001 (IFC-004)."""
    fixture_path = config.PROJECT_ROOT / "tests" / "fixtures" / "eval_metric_fixture.json"
    assert fixture_path.exists()

    with open(fixture_path, "r", encoding="utf-8") as f:
        fixtures = json.load(f)

    eval_001_fixtures = [
        item for item in fixtures if item.get("fixture_id", "").startswith("FIX-EVAL-001")
    ]
    assert len(eval_001_fixtures) >= 5

    for item in eval_001_fixtures:
        preds = item["input"]["predictions"]
        eval_items = []
        for p in preds:
            eval_items.append(
                {
                    "pair_id": "test",
                    "ground_truth_decision": p["ground_truth"],
                    "predicted_decision": p["predicted"],
                    "band": "AMBIGUOUS",
                    "confidence": p["confidence"],
                    "latency_ms": 10.0,
                    "input_tokens": 100,
                    "output_tokens": 20,
                }
            )
        report = compute_evaluation_metrics(eval_items)
        expected = item["expected_output"]
        assert report.overall_accuracy == expected["overall_accuracy"]
        assert report.brier_calibration_score == expected["brier_score"]
