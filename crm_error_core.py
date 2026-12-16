"""Root-level exception leaf module for early bootstrap and config validation.

CRM Intelligence Layer — Phase H4 (SRR-CFG-002 / ADR-H4-005 Amended)
"""

from __future__ import annotations

from typing import ClassVar

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────


class CrmIntelligenceError(Exception):
    """Base exception for all domain errors. Default exit code 2."""

    exit_code: ClassVar[int] = 2


class ConfigurationError(CrmIntelligenceError):
    """Raised on invalid environment variables or path anchoring failures."""

    exit_code: ClassVar[int] = 1
