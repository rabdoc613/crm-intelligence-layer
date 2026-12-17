"""Stage 0: Preflight verification probe for local Ollama engine.

Verifies localhost:11434 reachability and confirms required model availability.
"""

from __future__ import annotations

import sys
import requests
from pydantic import ValidationError

from config import (
    OLLAMA_EMBED_MODEL,
    OLLAMA_MODEL,
    REQUEST_TIMEOUT_SECONDS,
    TAGS_ENDPOINT,
)
from src.crm_intelligence.errors import (
    ConfigurationError,
    MalformedResponseError,
    ServiceUnavailableError,
)
from src.crm_intelligence.schemas import OllamaTagsResponse, PreflightReport

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.3.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────


def _is_model_available(required: str, discovered: tuple[str, ...]) -> bool:
    """Return True if the required model tag is installed."""
    if required in discovered:
        return True
    if ":" not in required:
        return f"{required}:latest" in discovered
    return False


def check_ollama_status(
    tags_url: str = TAGS_ENDPOINT,
    generation_model: str = OLLAMA_MODEL,
    embedding_model: str = OLLAMA_EMBED_MODEL,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> PreflightReport:
    """Check whether Ollama is reachable and all required models are installed."""
    if not tags_url or not generation_model or not embedding_model:
        raise ConfigurationError("tags_url, generation_model, and embedding_model must be non-empty strings.")

    if timeout <= 0:
        raise ConfigurationError("timeout must be a positive integer.")

    try:
        response = requests.get(tags_url, timeout=timeout)
        response.raise_for_status()
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return PreflightReport(
            server_running=False,
            generation_model_available=False,
            embedding_model_available=False,
            missing_models=(generation_model, embedding_model),
            discovered_models=(),
            status_message="Could not connect to Ollama. Ensure 'ollama serve' is running.",
        )
    except requests.exceptions.HTTPError as exc:
        raise ServiceUnavailableError(f"Ollama endpoint responded with HTTP {response.status_code}") from exc

    try:
        payload = response.json()
        if not isinstance(payload, dict) or "models" not in payload:
            raise MalformedResponseError("Ollama /api/tags response missing 'models' key")
        parsed = OllamaTagsResponse(**payload)
    except (ValueError, ValidationError) as exc:
        raise MalformedResponseError(f"Invalid JSON payload from /api/tags: {exc}") from exc

    discovered_names = tuple(m.name for m in parsed.models)
    gen_found = _is_model_available(generation_model, discovered_names)
    embed_found = _is_model_available(embedding_model, discovered_names)

    missing = tuple(
        model
        for model, found in ((generation_model, gen_found), (embedding_model, embed_found))
        if not found
    )

    return PreflightReport(
        server_running=True,
        generation_model_available=gen_found,
        embedding_model_available=embed_found,
        missing_models=missing,
        discovered_models=discovered_names,
        status_message="Ollama server reachable and verified.",
    )


def main() -> int:
    """CLI Entrypoint for Stage 0 verification."""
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
    print(f"       Installed Models: {list(result.discovered_models)}")

    if not result.generation_model_available or not result.embedding_model_available:
        for missing in result.missing_models:
            print(f"[WARN] Required model '{missing}' not found.")
            print(f"       Run 'ollama pull {missing}' to install.")
        return 1

    print(f"[PASS] All required models ready: {OLLAMA_MODEL}, {OLLAMA_EMBED_MODEL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
