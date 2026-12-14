"""Package export contract: every symbol in __all__ resolves from a submodule."""

from __future__ import annotations

import src.crm_intelligence as pkg


def test_reexport_resolution() -> None:
    assert len(pkg.__all__) == len(set(pkg.__all__))
    for name in pkg.__all__:
        assert hasattr(pkg, name), f"{name} missing from package namespace"


def test_exports_are_reexports_not_definitions() -> None:
    for name in pkg.__all__:
        obj = getattr(pkg, name)
        assert getattr(obj, "__module__", "") != pkg.__name__, (
            f"{name} is defined in __init__.py; it must be imported from a submodule"
        )
