"""Atomic JSONL Audit Log & HITL Queue Writer (Stage 3).

CRM Intelligence Layer — Phase H3.
"""

from __future__ import annotations

import json
import pathlib
from dataclasses import asdict

from config import AUDIT_LOG_PATH, HITL_QUEUE_PATH
from src.crm_intelligence.errors import GovernanceError
from src.crm_intelligence.schemas import AuditLogEntry, HitlQueueItem

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-15"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261215-H3"
# ─────────────────────────────────────────────────────────────


def write_audit_log_entry(
    entry: AuditLogEntry,
    log_path: pathlib.Path | None = None,
) -> None:
    """Append immutable decision audit record to JSONL log file with atomic write.

    Args:
        entry: AuditLogEntry dataclass instance to persist.
        log_path: Optional explicit file path. Defaults to config.AUDIT_LOG_PATH.

    Raises:
        GovernanceError: If directory creation or file appending fails.
    """
    target_path = log_path if log_path is not None else AUDIT_LOG_PATH
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(asdict(entry), ensure_ascii=False)
        with open(target_path, "a", encoding="utf-8", errors="strict") as fh:
            fh.write(serialized + "\n")
    except Exception as exc:
        raise GovernanceError(f"Failed to append audit log entry: {exc}") from exc


def enqueue_hitl_ticket(
    item: HitlQueueItem,
    queue_path: pathlib.Path | None = None,
) -> None:
    """Append review payload to pending HITL queue JSONL file with atomic write.

    Args:
        item: HitlQueueItem dataclass instance to enqueue.
        queue_path: Optional explicit file path. Defaults to config.HITL_QUEUE_PATH.

    Raises:
        GovernanceError: If directory creation or file appending fails.
    """
    target_path = queue_path if queue_path is not None else HITL_QUEUE_PATH
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        serialized = json.dumps(asdict(item), ensure_ascii=False)
        with open(target_path, "a", encoding="utf-8", errors="strict") as fh:
            fh.write(serialized + "\n")
    except Exception as exc:
        raise GovernanceError(f"Failed to enqueue HITL ticket: {exc}") from exc
