"""Unit Tests for Gate 3b Factuality & Entity Provenance Probe."""

from __future__ import annotations

import pytest
from src.crm_intelligence.factuality_probe import verify_entity_provenance


def test_factuality_probe_valid_entities() -> None:
    valid_ids = {"ACC-001", "ACC-002"}
    passed, reason = verify_entity_provenance(["ACC-001", "ACC-002"], valid_ids)
    assert passed is True
    assert reason is None


def test_factuality_probe_single_valid_entity() -> None:
    valid_ids = {"ACC-001", "ACC-002"}
    passed, reason = verify_entity_provenance(["ACC-001"], valid_ids)
    assert passed is True
    assert reason is None


def test_factuality_probe_rejects_hallucinations() -> None:
    valid_ids = {"ACC-001", "ACC-002"}
    passed, reason = verify_entity_provenance(["ACC-001", "ACC-999"], valid_ids)
    assert passed is False
    assert reason is not None
    assert "Invented entity references detected: ACC-999" in reason


def test_factuality_probe_rejects_hallucinated_entities() -> None:
    valid_ids = {"ACC-0001", "ACC-0002"}
    passed, reason = verify_entity_provenance(["ACC-0001", "ACC-9999_INVENTED"], valid_ids)
    assert passed is False
    assert reason is not None
    assert "ACC-9999_INVENTED" in reason


def test_factuality_probe_empty_references() -> None:
    valid_ids = {"ACC-001", "ACC-002"}
    passed, reason = verify_entity_provenance([], valid_ids)
    assert passed is False
    assert "Zero entity references provided" in (reason or "")


def test_factuality_probe_empty_valid_ids() -> None:
    passed, reason = verify_entity_provenance(["ACC-001"], set())
    assert passed is False
    assert "Validation context missing valid account IDs" in (reason or "")
