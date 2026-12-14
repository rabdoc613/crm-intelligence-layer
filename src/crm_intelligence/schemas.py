"""Pydantic v2 schemas and envelopes for boundary validation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Tuple
from pydantic import BaseModel, ConfigDict, Field

__version__ = "1.2.0"
__canonical__ = True


class OllamaModelTag(BaseModel):
    """Model descriptor entry inside /api/tags."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    name: str = Field(..., min_length=1)
    modified_at: str | None = None
    size: int | None = None


class OllamaTagsResponse(BaseModel):
    """Envelope for Ollama /api/tags JSON output."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    models: Tuple[OllamaModelTag, ...] = Field(default_factory=tuple)


class PreflightReport(BaseModel):
    """Immutable data envelope for Stage 0 preflight verification results."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    server_running: bool
    generation_model_available: bool
    embedding_model_available: bool
    missing_models: Tuple[str, ...] = Field(default_factory=tuple)
    discovered_models: Tuple[str, ...] = Field(default_factory=tuple)
    status_message: str


@dataclass(frozen=True)
class NormalizedAccount:
    """Immutable data envelope representing normalized account entity."""

    account_id: str
    raw_name: str
    normalized_name: str
    clean_domain: str | None
    phonetic_key: str
    phone_digits: str | None
    address_tokens: str | None
    source_system: str


@dataclass(frozen=True)
class CandidatePair:
    """Immutable data envelope representing high-probability duplicate candidate pair."""

    pair_id: str
    source_account_id: str
    target_account_id: str
    block_type: str
    name_similarity: float
    address_similarity: float
    exact_domain_match: bool
    exact_phone_match: bool
    composite_score: float