"""Centralized Configuration Module with Pydantic v2 Validation."""

from __future__ import annotations

import os
import pathlib
from typing import Final, Mapping
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field

__version__ = "1.3.0"
__canonical__ = True

PROJECT_ROOT: Final[pathlib.Path] = pathlib.Path(__file__).resolve().parent

load_dotenv(PROJECT_ROOT / ".env")


class Settings(BaseModel):
    """Immutable environment settings definition."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    OLLAMA_HOST: str = Field(default="http://localhost:11434")
    OLLAMA_MODEL: str = Field(default="llama3.2:3b", min_length=1)
    OLLAMA_EMBED_MODEL: str = Field(default="nomic-embed-text", min_length=1)
    REQUEST_TIMEOUT_SECONDS: int = Field(default=120, gt=0, le=3600)
    BLOCKING_MIN_COMPOSITE_SCORE: float = Field(default=0.65, ge=0.0, le=1.0)
    JARO_WINKLER_WEIGHT: float = Field(default=0.50, ge=0.0, le=1.0)
    LEVENSHTEIN_WEIGHT: float = Field(default=0.30, ge=0.0, le=1.0)
    EXACT_DOMAIN_BONUS: float = Field(default=0.20, ge=0.0, le=1.0)


def load_settings(env_override: Mapping[str, str] | None = None) -> Settings:
    """Load and validate settings from environment or explicit dictionary."""
    env_source = os.environ if env_override is None else env_override
    try:
        settings_obj = Settings.model_validate(dict(env_source))
        host = settings_obj.OLLAMA_HOST.lower()
        if not (host.startswith("http://") or host.startswith("https://")):
            raise ValueError(f"OLLAMA_HOST must use http:// or https:// scheme, got: {host}")
        return settings_obj
    except Exception as exc:
        from src.crm_intelligence.errors import ConfigurationError

        raise ConfigurationError(f"Configuration validation failed: {exc}") from exc


_SETTINGS: Final[Settings] = load_settings()

OLLAMA_BASE_URL: Final[str] = _SETTINGS.OLLAMA_HOST.rstrip("/")
TAGS_ENDPOINT: Final[str] = f"{OLLAMA_BASE_URL}/api/tags"
OLLAMA_GENERATION_MODEL: Final[str] = _SETTINGS.OLLAMA_MODEL
OLLAMA_EMBEDDING_MODEL: Final[str] = _SETTINGS.OLLAMA_EMBED_MODEL
REQUEST_TIMEOUT_SECONDS: Final[int] = _SETTINGS.REQUEST_TIMEOUT_SECONDS

BLOCKING_MIN_COMPOSITE_SCORE: Final[float] = _SETTINGS.BLOCKING_MIN_COMPOSITE_SCORE
JARO_WINKLER_WEIGHT: Final[float] = _SETTINGS.JARO_WINKLER_WEIGHT
LEVENSHTEIN_WEIGHT: Final[float] = _SETTINGS.LEVENSHTEIN_WEIGHT
EXACT_DOMAIN_BONUS: Final[float] = _SETTINGS.EXACT_DOMAIN_BONUS

DATA_DIR: Final[pathlib.Path] = PROJECT_ROOT / "data"
SYNTHETIC_DIR: Final[pathlib.Path] = DATA_DIR / "synthetic"
SQL_DIR: Final[pathlib.Path] = PROJECT_ROOT / "sql"
SCHEMA_SQL_PATH: Final[pathlib.Path] = SQL_DIR / "schema.sql"
CANDIDATE_SQL_PATH: Final[pathlib.Path] = SQL_DIR / "candidate_schema.sql"
DUCKDB_PATH: Final[pathlib.Path] = SYNTHETIC_DIR / "crm_records.duckdb"