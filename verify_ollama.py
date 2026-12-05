"""
Stage 0: Preflight verification probe for local Ollama engine.

Verifies localhost:11434 reachability and confirms required model availability
for both generation (llama3.2:3b) and vector embedding (nomic-embed-text).
"""

# ── PROVENANCE ──────────────────────────────────────────────────────────────
# Ported from: ollama_agent_sandbox (commit: 2e76dfb)
# Original module: verify_ollama.py
# Adaptation: Multi-model verification (llama3.2:3b + nomic-embed-text)
#             Conformed to centralized root config.py and frozen PreflightReport
# ─────────────────────────────────────────────────────────────────────────────

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.1"
__last_modified__: str = "2026-12-05"
__canonical__: bool = True
__spec_version__: str = "Python_Strategist_V2.2"
# ─────────────────────────────────────────────────────────────

import sys
from dataclasses import dataclass
from typing import Final
import requests

from config import (
    TAGS_ENDPOINT,
    OLLAMA_GENERATION_MODEL,
    OLLAMA_EMBEDDING_MODEL,
    REQUEST_TIMEOUT_SECONDS,
)


@dataclass(frozen=True)
class PreflightReport:
    """Immutable data envelope for Stage 0 preflight verification results."""

    server_running: bool
    generation_model_available: bool
    embedding_model_available: bool
    missing_models: list[str]
    discovered_models: list[str]
    status_message: str


def _is_model_available(required: str, discovered: list[str]) -> bool:
    """Return True if the required model tag is installed.

    Matching rules:
        - Exact tag match always counts.
        - If the required name carries no tag, ``<name>:latest`` also counts.
        - A tagged requirement (e.g. ``llama3.2:3b``) is never satisfied by a
          different tag (e.g. ``llama3.2:1b`` or ``llama3.2:latest``).

    Args:
        required: Required model identifier, with or without a tag.
        discovered: Model names reported by the Ollama tags endpoint.

    Returns:
        True if the requirement is satisfied, otherwise False.
    """
    if required in discovered:
        return True
    if ":" not in required:
        return f"{required}:latest" in discovered
    return False


def check_ollama_status(
    tags_url: str = TAGS_ENDPOINT,
    generation_model: str = OLLAMA_GENERATION_MODEL,
    embedding_model: str = OLLAMA_EMBEDDING_MODEL,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> PreflightReport:
    """Check whether Ollama is reachable and all required models are installed.

    Args:
        tags_url: URL to Ollama tags endpoint.
        generation_model: Generation model tag to verify.
        embedding_model: Embedding model tag to verify.
        timeout: Request timeout in seconds.

    Returns:
        PreflightReport dataclass containing status booleans, missing models, and diagnostic messages.

    Raises:
        ValueError: If tags_url or model strings are empty, or timeout is not positive.
        RuntimeError: If Ollama responds with an unhandled HTTP error code.
    """
    if not tags_url or not generation_model or not embedding_model:
        raise ValueError("tags_url, generation_model, and embedding_model must be non-empty strings.")

    if timeout <= 0:
        raise ValueError("timeout must be a positive integer.")

    required_models: Final[list[str]] = [generation_model, embedding_model]

    try:
        response = requests.get(tags_url, timeout=timeout)
        response.raise_for_status()

        raw_models: list[dict[str, object]] = response.json().get("models", [])
        discovered_names: list[str] = [
            str(m.get("name", "")) for m in raw_models if isinstance(m, dict) and "name" in m
        ]

        gen_found = _is_model_available(generation_model, discovered_names)
        embed_found = _is_model_available(embedding_model, discovered_names)
        missing: list[str] = [
            model
            for model, found in ((generation_model, gen_found), (embedding_model, embed_found))
            if not found
        ]

        return PreflightReport(
            server_running=True,
            generation_model_available=gen_found,
            embedding_model_available=embed_found,
            missing_models=missing,
            discovered_models=discovered_names,
            status_message="Ollama server reachable and verified.",
        )

    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return PreflightReport(
            server_running=False,
            generation_model_available=False,
            embedding_model_available=False,
            missing_models=list(required_models),
            discovered_models=[],
            status_message="Could not connect to Ollama. Ensure 'ollama serve' is running.",
        )
    except requests.exceptions.HTTPError as exc:
        raise RuntimeError(f"Ollama endpoint responded with HTTP {response.status_code}") from exc


def main() -> int:
    """CLI Entrypoint for Stage 0 verification.

    Returns:
        0: Server is reachable and all required models are present.
        1: Server is reachable, but one or more target models are missing.
        2: Server is not reachable or unhandled network failure occurred.
    """
    print("─── Running Stage 0 Preflight Probe ───")
    try:
        result = check_ollama_status()
    except Exception as exc:
        print(f"[FATAL ERROR] Unexpected exception during preflight probe: {exc}", file=sys.stderr)
        return 2

    if not result.server_running:
        print(f"[FAIL] {result.status_message}")
        return 2

    print(f"[PASS] {result.status_message}")
    print(f"       Installed Models: {result.discovered_models}")

    if not result.generation_model_available or not result.embedding_model_available:
        for missing in result.missing_models:
            print(f"[WARN] Required model '{missing}' not found.")
            print(f"       Run 'ollama pull {missing}' to install.")
        return 1

    print(f"[PASS] All required models ready: {OLLAMA_GENERATION_MODEL}, {OLLAMA_EMBEDDING_MODEL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())