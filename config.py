"""
Centralized Configuration Module for CRM Intelligence Layer.

Defines deterministic project root path anchoring, Ollama daemon endpoints,
model specifications, and operational timeout budgets.
"""

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-05"
__canonical__: bool = True
__spec_version__: str = "Python_Strategist_V2.2"
# ─────────────────────────────────────────────────────────────

import os
import pathlib
from typing import Final
from dotenv import load_dotenv

# Path Anchoring Rule (FP-004 / R-001)
PROJECT_ROOT: Final[pathlib.Path] = pathlib.Path(__file__).resolve().parent

# Load local environment overrides if present
load_dotenv(PROJECT_ROOT / ".env")

# Ollama Substrate Configuration
OLLAMA_BASE_URL: Final[str] = os.getenv("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
TAGS_ENDPOINT: Final[str] = f"{OLLAMA_BASE_URL}/api/tags"
OLLAMA_GENERATION_MODEL: Final[str] = os.getenv("OLLAMA_MODEL", "llama3.2:3b")
OLLAMA_EMBEDDING_MODEL: Final[str] = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

# Operational Budgets
REQUEST_TIMEOUT_SECONDS: Final[int] = int(os.getenv("REQUEST_TIMEOUT_SECONDS", "120"))