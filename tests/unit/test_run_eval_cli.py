"""Unit Tests for eval/run_eval.py CLI Entry Point (IFC-003)."""

from __future__ import annotations

import json
import pytest

import config
from eval import run_eval


def test_run_eval_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        run_eval.main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "CRM Intelligence Layer" in captured.out


def test_run_eval_cli_success(tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    # Isolate report generation from git-tracked eval/ directory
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
    ]
    with open(golden_file, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")

    exit_code = run_eval.main(["--golden-set", str(golden_file)])
    assert exit_code == 0
    assert (tmp_path / "tco_test.md").exists()
    assert (tmp_path / "retrieval_test.md").exists()


def test_run_eval_cli_missing_dataset() -> None:
    exit_code = run_eval.main(["--golden-set", "/path/to/missing/dataset.jsonl"])
    assert exit_code == 2
