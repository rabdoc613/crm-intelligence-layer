"""CLI Probe Unit & Exit Code Contract Tests for verify_adjudication.py (IFC-003)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
import pytest

from verify_adjudication import main, parse_args


def test_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.min_score == 0.40
    assert args.max_score == 0.95


@patch("verify_adjudication.get_connection")
@patch("verify_adjudication.execute_adjudication_pipeline")
def test_main_success_exit_0(mock_exec: MagicMock, mock_conn: MagicMock) -> None:
    decision_mock = MagicMock(
        candidate_pair_id="PAIR-001",
        decision="MERGE",
        confidence=0.92,
        dominant_signal="domain",
    )
    mock_exec.return_value = [decision_mock]
    exit_code = main([])
    assert exit_code == 0


@patch("verify_adjudication.get_connection")
@patch("verify_adjudication.execute_adjudication_pipeline")
def test_main_no_pairs_exit_1(mock_exec: MagicMock, mock_conn: MagicMock) -> None:
    mock_exec.return_value = []
    exit_code = main([])
    assert exit_code == 1


@patch("verify_adjudication.get_connection")
@patch("verify_adjudication.execute_adjudication_pipeline")
def test_main_fatal_error_exit_2(mock_exec: MagicMock, mock_conn: MagicMock) -> None:
    mock_exec.side_effect = RuntimeError("Fatal Database Connection Crash")
    exit_code = main([])
    assert exit_code == 2
