"""Centralized Database Persistence Repository Package.

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

from src.crm_intelligence.repository.candidates import (
    fetch_candidate_pairs,
    save_candidate_pairs,
)
from src.crm_intelligence.repository.connection import get_db_connection
from src.crm_intelligence.repository.schema_manager import initialize_database_schema

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE1-REV1"
# ─────────────────────────────────────────────────────────────

__all__ = [
    "get_db_connection",
    "initialize_database_schema",
    "save_candidate_pairs",
    "fetch_candidate_pairs",
]
