"""Local LLM Inference, Prompt Rendering & Deterministic Schema Validation.

CRM Intelligence Layer — Phase H2
"""

from __future__ import annotations

import json
import logging
import pathlib
import time
from typing import Any, Final
import jsonschema
import requests

from config import (
    ADJUDICATION_MAX_TOKENS,
    ADJUDICATION_SEED,
    ADJUDICATION_TEMPERATURE,
    ADJUDICATION_TOP_P,
    GENERATE_ENDPOINT,
    OLLAMA_MODEL,
    PROMPT_DIR,
    REQUEST_TIMEOUT_SECONDS,
)
from src.crm_intelligence.errors import (
    AdjudicationError,
    ConfigurationError,
    ServiceUnavailableError,
)
from src.crm_intelligence.schemas import (
    DECISION_JSON_SCHEMA,
    AdjudicationDecision,
    HybridContextPayload,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.1.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4-REV1"
# ─────────────────────────────────────────────────────────────

logger: Final[logging.Logger] = logging.getLogger(__name__)


def format_adjudication_prompt(
    context: HybridContextPayload,
    prompt_template_path: pathlib.Path | None = None,
) -> tuple[str, str]:
    """Render system and user prompt templates using hybrid context payload."""
    template_file = (
        prompt_template_path
        or (PROMPT_DIR / "v1.0.0" / "duplicate_adjudication.md")
    )

    if not template_file.exists():
        raise ConfigurationError(f"Prompt template not found at {template_file}")

    content = template_file.read_text(encoding="utf-8")
    parts = content.split("---")

    if len(parts) < 3:
        raise ConfigurationError(
            f"Invalid prompt template format in {template_file}; missing frontmatter"
        )

    # Deterministic template parser without external template engine baggage
    system_block = parts[1].replace("system: |", "").strip()
    user_template = parts[2].strip()

    # Variable substitution
    src = context.source_account
    tgt = context.target_account

    rendered_user = (
        user_template.replace("{{ candidate_pair_id }}", context.candidate_pair_id)
        .replace("{{ source_account.account_id }}", src.account_id)
        .replace("{{ source_account.name }}", src.name)
        .replace("{{ source_account.domain or \"N/A\" }}", src.domain or "N/A")
        .replace("{{ source_account.phone or \"N/A\" }}", src.phone or "N/A")
        .replace("{{ source_account.billing_address or \"N/A\" }}", src.billing_address or "N/A")
        .replace("{{ source_account.industry or \"N/A\" }}", src.industry or "N/A")
        .replace("{{ source_account.source_system }}", src.source_system)
        .replace("{{ source_account.ticket_count }}", str(src.ticket_count))
        .replace("{{ source_account.contact_email_domains | join(', ') }}", ", ".join(src.contact_email_domains) or "None")
        .replace("{{ \"%.2f\" | format(source_account.active_mrr_usd) }}", f"{src.active_mrr_usd:.2f}")
        .replace("{{ target_account.account_id }}", tgt.account_id)
        .replace("{{ target_account.name }}", tgt.name)
        .replace("{{ target_account.domain or \"N/A\" }}", tgt.domain or "N/A")
        .replace("{{ target_account.phone or \"N/A\" }}", tgt.phone or "N/A")
        .replace("{{ target_account.billing_address or \"N/A\" }}", tgt.billing_address or "N/A")
        .replace("{{ target_account.industry or \"N/A\" }}", tgt.industry or "N/A")
        .replace("{{ target_account.source_system }}", tgt.source_system)
        .replace("{{ target_account.ticket_count }}", str(tgt.ticket_count))
        .replace("{{ target_account.contact_email_domains | join(', ') }}", ", ".join(tgt.contact_email_domains) or "None")
        .replace("{{ \"%.2f\" | format(target_account.active_mrr_usd) }}", f"{tgt.active_mrr_usd:.2f}")
    )

    # Render retrieved chunks block
    if context.retrieved_chunks:
        chunk_lines = [
            f"- [{c.source_type} | Account: {c.account_id}]: {c.text_content}"
            for c in context.retrieved_chunks
        ]
        rendered_chunks = "\n".join(chunk_lines)
    else:
        rendered_chunks = "- (No additional unstructured ticket or note context available)"

    # Replace Jinja loop container
    chunk_start = rendered_user.find("{% if retrieved_chunks %}")
    chunk_end = rendered_user.find("{% endif %}")
    if chunk_start != -1 and chunk_end != -1:
        rendered_user = (
            rendered_user[:chunk_start]
            + rendered_chunks
            + rendered_user[chunk_end + len("{% endif %}"):]
        )

    return system_block, rendered_user


def validate_adjudication_response(
    raw_json: dict[str, Any],
    valid_account_ids: set[str],
) -> dict[str, Any]:
    """Validate parsed LLM JSON against strict JSON schema and referenced entities."""
    try:
        jsonschema.validate(instance=raw_json, schema=DECISION_JSON_SCHEMA)
    except jsonschema.ValidationError as exc:
        raise AdjudicationError(f"LLM output violated JSON schema: {exc.message}") from exc

    # Enforce boundary: referenced entities must exist in valid_account_ids
    for ref_id in raw_json.get("referenced_entities", []):
        if ref_id not in valid_account_ids:
            logger.warning(
                "LLM referenced entity '%s' outside valid set %s; filtering",
                ref_id,
                valid_account_ids,
            )

    return raw_json


def adjudicate_candidate_pair(
    context: HybridContextPayload,
    endpoint: str = GENERATE_ENDPOINT,
    model: str = OLLAMA_MODEL,
    timeout: int = REQUEST_TIMEOUT_SECONDS,
) -> AdjudicationDecision:
    """Dispatch adjudication prompt to local Ollama daemon, validate, and return decision."""
    system_prompt, user_prompt = format_adjudication_prompt(context)
    valid_ids = {context.source_account.account_id, context.target_account.account_id}

    payload = {
        "model": model,
        "system": system_prompt,
        "prompt": user_prompt,
        "format": "json",
        "stream": False,
        "options": {
            "temperature": ADJUDICATION_TEMPERATURE,
            "top_p": ADJUDICATION_TOP_P,
            "num_predict": ADJUDICATION_MAX_TOKENS,
            "seed": ADJUDICATION_SEED,
        },
    }

    max_retries = 3
    raw_response_text = ""
    prompt_eval_count = 0
    eval_count = 0
    t0 = time.perf_counter()

    for attempt in range(max_retries):
        try:
            resp = requests.post(endpoint, json=payload, timeout=timeout)
            resp.raise_for_status()
            data = resp.json()
            raw_response_text = data.get("response", "")
            prompt_eval_count = int(data.get("prompt_eval_count", 0))
            eval_count = int(data.get("eval_count", 0))
            break
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as exc:
            if attempt == max_retries - 1:
                raise ServiceUnavailableError(
                    f"Ollama generation endpoint unreachable at {endpoint}"
                ) from exc
            time.sleep(2**attempt)
        except requests.exceptions.HTTPError as exc:
            raise AdjudicationError(f"Ollama HTTP error during adjudication: {exc}") from exc
        except Exception as exc:
            raise AdjudicationError(f"Unexpected error during LLM invocation: {exc}") from exc

    inference_latency_ms = int((time.perf_counter() - t0) * 1000)

    # Parse and Validate JSON
    decision_val = "NEEDS_HUMAN"
    confidence_val = 0.0
    rationale_val = "Fallback adjudication: LLM output malformed or failed validation."
    ref_entities: tuple[str, ...] = tuple(valid_ids)
    dominant_signal_val = "context_chunks"

    try:
        parsed_json = json.loads(raw_response_text)
        validated = validate_adjudication_response(parsed_json, valid_ids)
        decision_val = validated["decision"]
        confidence_val = float(validated["confidence"])
        rationale_val = str(validated["rationale"])[:500]
        ref_entities = tuple(
            e for e in validated["referenced_entities"] if e in valid_ids
        ) or tuple(valid_ids)
        dominant_signal_val = validated["dominant_signal"]
    except Exception as exc:
        logger.warning(
            "Adjudication JSON validation failed for pair %s: %s; using safe fallback",
            context.candidate_pair_id,
            exc,
        )

    decision_id = f"adj_{context.candidate_pair_id}_{int(time.time())}"

    return AdjudicationDecision(
        decision_id=decision_id,
        candidate_pair_id=context.candidate_pair_id,
        source_account_id=context.source_account.account_id,
        target_account_id=context.target_account.account_id,
        decision=decision_val,
        confidence=confidence_val,
        rationale=rationale_val,
        referenced_entities=ref_entities,
        dominant_signal=dominant_signal_val,
        model_version=model,
        prompt_version="1.0.0",
        retrieval_latency_ms=context.retrieval_latency_ms,
        inference_latency_ms=inference_latency_ms,
        input_tokens=prompt_eval_count,
        output_tokens=eval_count,
    )
