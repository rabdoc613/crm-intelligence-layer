"""Pydantic v2 schemas and envelopes for boundary validation."""

from __future__ import annotations

from typing import Tuple
from pydantic import BaseModel, ConfigDict, Field

__version__ = "1.1.0"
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
    """Immutable data envelope for Stage 0 preflight verification results.
    
    Fields mirror exact legacy verify_ollama contract while enforcing
    immutable tuple storage for collections (FP-014).
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    server_running: bool
    generation_model_available: bool
    embedding_model_available: bool
    missing_models: Tuple[str, ...] = Field(default_factory=tuple)
    discovered_models: Tuple[str, ...] = Field(default_factory=tuple)
    status_message: str
