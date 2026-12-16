"""Unit Tests for eval/run_eval.py CLI Entry Point (IFC-003).

CRM Intelligence Layer — Phase H4 Benchmark CLI Seam Verification.
"""

from __future__ import annotations

import pytest
import sys
import pathlib

import config
from eval import run_eval


def test_run_eval_cli_help(capsys):
    with pytest.raises(SystemExit) as exc_info:
        run_eval.main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "--golden-set" in captured.out


def test_run_eval_cli_success(tmp_path, monkeypatch):
    golden_file = tmp_path / "test_golden.jsonl"
    golden_file.write_text(
        '{"pair_id":"G1","source_account_id":"A1","target_account_id":"A2","composite_score":0.98,"ground_truth_decision":"MERGE","band":"AUTO_PASS"}\n'
        '{"pair_id":"G2","source_account_id":"A3","target_account_id":"A4","composite_score":0.20,"ground_truth_decision":"DISTINCT","band":"AUTO_REJECT"}\n',
        encoding="utf-8",
    )

    exit_code = run_eval.main(["--golden-set", str(golden_file)])
    assert exit_code == 0


def test_run_eval_cli_missing_dataset():
    exit_code = run_eval.main(["--golden-set", "/path/to/missing/dataset.jsonl"])
    assert exit_code == 2
