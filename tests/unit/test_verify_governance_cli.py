"""Unit Tests for verify_governance.py CLI Entry Point (IFC-003)."""

from __future__ import annotations

import pytest
from verify_governance import parse_args


def test_parse_args_defaults() -> None:
    args = parse_args([])
    assert args.dry_run is False
    assert args.verbose is False


def test_parse_args_flags() -> None:
    args = parse_args(["--dry-run", "--verbose"])
    assert args.dry_run is True
    assert args.verbose is True
