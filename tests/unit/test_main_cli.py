"""Unit Tests for main.py CLI Entry Point (IFC-003).

CRM Intelligence Layer — Phase H4 CLI Seam Verification.
"""

from __future__ import annotations

import duckdb
import pytest

import main
from src.crm_intelligence.schemas import PipelineRunSummary

_REAL_DUCKDB_CONNECT = duckdb.connect


def test_main_cli_help(capsys):
    with pytest.raises(SystemExit) as exc_info:
        main.main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "--dry-run" in captured.out
    assert "--db-path" in captured.out


def test_main_cli_dry_run_success(monkeypatch):
    def mock_run_full_pipeline(*args, **kwargs):
        return PipelineRunSummary(
            total_candidates_discovered=5,
            auto_pass_bypassed=2,
            auto_reject_bypassed=2,
            ambiguous_adjudicated=1,
            total_committed=3,
            total_hitl_queued=0,
            total_rejected_validation=0,
            total_execution_ms=120,
            audit_entries_written=0,
        )

    monkeypatch.setattr("main.run_full_pipeline", mock_run_full_pipeline)
    monkeypatch.setattr("duckdb.connect", lambda path: _REAL_DUCKDB_CONNECT(":memory:"))

    exit_code = main.main(["--dry-run"])
    assert exit_code == 0


def test_main_cli_zero_candidates_warning(monkeypatch):
    def mock_run_empty(*args, **kwargs):
        return PipelineRunSummary(
            total_candidates_discovered=0,
            auto_pass_bypassed=0,
            auto_reject_bypassed=0,
            ambiguous_adjudicated=0,
            total_committed=0,
            total_hitl_queued=0,
            total_rejected_validation=0,
            total_execution_ms=10,
            audit_entries_written=0,
        )

    monkeypatch.setattr("main.run_full_pipeline", mock_run_empty)
    monkeypatch.setattr("duckdb.connect", lambda path: _REAL_DUCKDB_CONNECT(":memory:"))

    exit_code = main.main(["--dry-run"])
    assert exit_code == 1
