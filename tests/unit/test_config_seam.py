"""Seam and isolation tests for configuration bootstrap (SRR-CFG-002 / ADR-H4-005)."""

from __future__ import annotations

import os
import subprocess
import sys
import crm_error_core
from crm_error_core import CrmIntelligenceError as RootBase
from src.crm_intelligence.errors import ConfigurationError as PkgConfigError
from src.crm_intelligence.errors import CrmIntelligenceError as PkgBase


def test_exception_class_identity() -> None:
    """Verify re-exported exceptions are identical class objects."""
    assert PkgConfigError is crm_error_core.ConfigurationError
    assert PkgBase is RootBase
    assert issubclass(PkgConfigError, RootBase)


def test_config_import_isolation_subprocess() -> None:
    """Verify importing config at bootstrap imports zero submodules from crm_intelligence."""
    code = """
import sys
import config
submods = [m for m in sys.modules if m.startswith('src') or m.startswith('crm_intelligence')]
print('SUBMODULES:', submods)
assert len(submods) == 0, f'Polluted sys.modules: {submods}'
"""
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, f"Import isolation failed: {res.stderr}"


def test_config_import_time_failure_subprocess() -> None:
    """Verify bad configuration raises ConfigurationError without circular ImportError."""
    env = dict(os.environ)
    env["AUTO_REJECT_CEILING"] = "0.99"
    res = subprocess.run(
        [sys.executable, "-c", "import config"],
        env=env,
        capture_output=True,
        text=True,
    )
    assert res.returncode == 1, f"Expected exit code 1, got {res.returncode}"
    assert "ConfigurationError" in res.stderr
    assert "Invalid configuration:" in res.stderr
    assert "must be strictly less than" in res.stderr
    assert "ImportError" not in res.stderr
    assert "partially initialized" not in res.stderr
    assert "RuntimeError" not in res.stderr
