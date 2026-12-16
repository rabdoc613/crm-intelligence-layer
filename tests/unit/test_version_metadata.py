"""Unit test for 4-field Version Metadata Standard compliance (P2-6).

Audits all 9 submodules in src/crm_intelligence/ for:
__version__, __last_modified__, __canonical__, and __spec_version__.
"""

from __future__ import annotations

import importlib
import pytest

MODULES_TO_CHECK = [
    "src.crm_intelligence.blocking",
    "src.crm_intelligence.scoring",
    "src.crm_intelligence.schemas",
    "src.crm_intelligence.db",
    "src.crm_intelligence.errors",
    "src.crm_intelligence.candidate_pipeline",
    "src.crm_intelligence.adjudicator",
    "src.crm_intelligence.vector_store",
    "src.crm_intelligence.orchestrator",
]


@pytest.mark.parametrize("module_path", MODULES_TO_CHECK)
def test_submodule_version_metadata_contract(module_path: str) -> None:
    """Verify that all 9 submodules expose mandatory 4-field version metadata."""
    mod = importlib.import_module(module_path)

    assert hasattr(mod, "__version__"), f"{module_path} missing __version__"
    assert isinstance(mod.__version__, str) and len(mod.__version__) > 0

    assert hasattr(mod, "__last_modified__"), f"{module_path} missing __last_modified__"
    assert isinstance(mod.__last_modified__, str) and len(mod.__last_modified__) > 0

    assert hasattr(mod, "__canonical__"), f"{module_path} missing __canonical__"
    assert mod.__canonical__ is True

    assert hasattr(mod, "__spec_version__"), f"{module_path} missing __spec_version__"
    assert isinstance(mod.__spec_version__, str) and len(mod.__spec_version__) > 0
