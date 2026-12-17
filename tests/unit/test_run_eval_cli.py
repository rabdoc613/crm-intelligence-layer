"""Unit Tests for Benchmark Evaluation CLI Runner.

CRM Intelligence Layer — Phase H5 CLI Test Suite.
"""

from __future__ import annotations

import json
import pathlib
import pytest

import config
from eval import run_eval


def test_run_eval_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Verify --help flag displays usage and exits cleanly with code 0."""
    with pytest.raises(SystemExit) as exc_info:
        run_eval.main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "CRM Intelligence Layer" in captured.out
    assert "--golden-set" in captured.out
    assert "--dry-run" in captured.out


def test_run_eval_cli_success(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify successful CLI evaluation run over a 5-record golden set (IFC-004)."""
    monkeypatch.setattr(config, "TCO_REPORT_PATH", tmp_path / "tco_test.md")
    monkeypatch.setattr(config, "RETRIEVAL_REPORT_PATH", tmp_path / "retrieval_test.md")

    golden_file = tmp_path / "test_golden.jsonl"
    records = [
        {
            "pair_id": "TEST-001",
            "ground_truth_decision": "MERGE",
            "composite_score": 0.98,
            "simulated_pred_decision": "MERGE",
            "simulated_confidence": 0.95,
            "simulated_input_tokens": 300,
            "simulated_output_tokens": 50,
        },
        {
            "pair_id": "TEST-002",
            "ground_truth_decision": "DISTINCT",
            "composite_score": 0.20,
            "simulated_pred_decision": "DISTINCT",
            "simulated_confidence": 0.90,
            "simulated_input_tokens": 250,
            "simulated_output_tokens": 40,
        },
        {
            "pair_id": "TEST-003",
            "ground_truth_decision": "MERGE",
            "composite_score": 0.75,
            "simulated_pred_decision": "MERGE",
            "simulated_confidence": 0.85,
            "simulated_input_tokens": 350,
            "simulated_output_tokens": 60,
        },
        {
            "pair_id": "TEST-004",
            "ground_truth_decision": "DISTINCT",
            "composite_score": 0.65,
            "simulated_pred_decision": "DISTINCT",
            "simulated_confidence": 0.80,
            "simulated_input_tokens": 320,
            "simulated_output_tokens": 55,
        },
        {
            "pair_id": "TEST-005",
            "ground_truth_decision": "MERGE",
            "composite_score": 0.96,
            "simulated_pred_decision": "MERGE",
            "simulated_confidence": 0.99,
            "simulated_input_tokens": 280,
            "simulated_output_tokens": 45,
        },
    ]
    with open(golden_file, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")

    exit_code = run_eval.main(["--golden-set", str(golden_file), "--dry-run"])
    assert exit_code == 0


def test_run_eval_cli_missing_dataset(tmp_path: pathlib.Path) -> None:
    """Verify exit code 2 when golden set path does not exist."""
    missing_path = tmp_path / "missing_dataset.jsonl"
    exit_code = run_eval.main(["--golden-set", str(missing_path)])
    assert exit_code == 2
