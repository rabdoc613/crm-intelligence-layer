"""Regression tests for referenced_entities normalization (Gate 3b input)."""

from __future__ import annotations

import pytest
from src.crm_intelligence.governance_pipeline import _parse_referenced_entities


@pytest.mark.parametrize(
    "raw, expected",
    [
        ('["ACC-001", "ACC-002"]', ("ACC-001", "ACC-002")),  # JSON array text (regression)
        ("['ACC-001', 'ACC-002']", ("ACC-001", "ACC-002")),  # Python repr text
        ("ACC-001, ACC-002", ("ACC-001", "ACC-002")),        # bare CSV
        (["ACC-001", "ACC-002"], ("ACC-001", "ACC-002")),    # native list
        (("ACC-001",), ("ACC-001",)),                        # native tuple
        ('["ACC-001"]', ("ACC-001",)),                       # single element
    ],
)
def test_parse_referenced_entities_formats(raw: object, expected: tuple[str, ...]) -> None:
    assert _parse_referenced_entities(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "   ", "[]", 42])
def test_parse_referenced_entities_fails_closed(raw: object) -> None:
    assert _parse_referenced_entities(raw) == ()
