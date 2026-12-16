"""Parity between .env.example keys and config.Settings fields."""

from __future__ import annotations

import re

from config import PROJECT_ROOT, Settings

_KEY = re.compile(r"^#?\s*([A-Z][A-Z0-9_]*)=", re.MULTILINE)
_NON_SETTINGS_KEYS = frozenset({"LOG_LEVEL"})


def _documented_keys() -> set[str]:
    text = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    return set(_KEY.findall(text))


def test_every_settings_field_is_documented() -> None:
    missing = set(Settings.model_fields) - _documented_keys()
    assert not missing, f"Settings fields absent from .env.example: {sorted(missing)}"


def test_no_unknown_keys_in_env_example() -> None:
    unknown = _documented_keys() - set(Settings.model_fields) - _NON_SETTINGS_KEYS
    assert not unknown, f"Keys in .env.example that Settings ignores: {sorted(unknown)}"
