"""Hop 3 Governance Pipeline Coordinator & Governed Transaction Engine.

CRM Intelligence Layer — Wave 5 Hotfix (SPEC-20261217-WAVE5-HOTFIX-REV1).
"""

from __future__ import annotations

import datetime
import json
import logging
import time
import uuid
import duckdb
import jsonschema

from config import (
    DUCKDB_PATH,
    GOVERNANCE_SQL_PATH,
    POLICY_CONFIDENCE_FLOOR,
    POLICY_HIGH_ARR_THRESHOLD_USD,
    REVERSIBILITY_MAX_TICKETS,
)
from src.crm_intelligence.audit_logger import enqueue_hitl_ticket, write_audit_log_entry
from src.crm_intelligence.context_assembler import fetch_structured_context
from src.crm_intelligence.errors import DatabaseError, InvalidInputError
from src.crm_intelligence.factuality_probe import verify_entity_provenance
from src.crm_intelligence.policy_gate import evaluate_policy_rules
from src.crm_intelligence.reversibility import check_action_reversibility
from src.crm_intelligence.schemas import (
    DECISION_JSON_SCHEMA,
    AdjudicationDecision,
    AuditLogEntry,
    HitlQueueItem,
    StructuredAccountContext,
    ValidationResult,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "2.1.0"
__last_modified__: str = "2026-12-17"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261217-WAVE5-HOTFIX-REV1"
# ─────────────────────────────────────────────────────────────

logger = logging.getLogger(__name__)

_WRAPPER_CHARS: str = "[](){}'\" "


def _parse_referenced_entities(raw: object) -> tuple[str, ...]:
    """Normalize a stored referenced_entities value into a tuple of ID strings."""
    if raw is None:
        return ()
    if isinstance(raw, (list, tuple)):
        return tuple(str(x).strip() for x in raw if str(x).strip())
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return ()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return tuple(str(x).strip() for x in parsed if str(x).strip())
        return tuple(
            token
            for token in (part.strip(_WRAPPER_CHARS) for part in text.split(","))
            if token
        )
    return ()


def _ensure_governance_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Ensure governance schema alterations and audit tables exist in DuckDB."""
    try:
        if GOVERNANCE_SQL_PATH.exists():
            with open(GOVERNANCE_SQL_PATH, "r", encoding="utf-8", errors="strict") as fh:
                ddl = fh.read()
            conn.execute(ddl)
        else:
            conn.execute("""
                ALTER TABLE accounts ADD COLUMN IF NOT EXISTS account_status VARCHAR DEFAULT 'active';
                ALTER TABLE accounts ADD COLUMN IF NOT EXISTS merged_into_account_id VARCHAR;
                ALTER TABLE accounts ADD COLUMN IF NOT EXISTS merged_at TIMESTAMP;
                ALTER TABLE accounts ADD COLUMN IF NOT EXISTS merged_audit_log_id VARCHAR;

                CREATE TABLE IF NOT EXISTS governance_audit_log (
                    audit_log_id VARCHAR PRIMARY KEY,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    candidate_pair_id VARCHAR NOT NULL,
                    source_account_id VARCHAR NOT NULL,
                    target_account_id VARCHAR NOT NULL,
                    final_disposition VARCHAR NOT NULL,
                    action_type VARCHAR NOT NULL,
                    hitl_queue_reason VARCHAR,
                    schema_passed BOOLEAN NOT NULL,
                    factuality_passed BOOLEAN NOT NULL,
                    policy_passed BOOLEAN NOT NULL,
                    reversibility_passed BOOLEAN NOT NULL,
                    execution_latency_ms INTEGER NOT NULL
                );
            """)
    except Exception as exc:
        raise DatabaseError(f"Failed initializing governance database schema: {exc}") from exc


def evaluate_decision_gates(
    decision: AdjudicationDecision,
    source_ctx: StructuredAccountContext,
    target_ctx: StructuredAccountContext,
    max_tickets_for_reversibility: int = REVERSIBILITY_MAX_TICKETS,
) -> ValidationResult:
    """Evaluate an adjudication decision against all deterministic validation gates (Gates 3a–3d)."""
    if decision is None or source_ctx is None or target_ctx is None:
        raise InvalidInputError("Decision and context parameters cannot be None")

    # Gate 3a: Schema check
    schema_passed = True
    decision_payload = {
        "decision": decision.decision,
        "confidence": float(decision.confidence),
        "rationale": decision.rationale,
        "referenced_entities": list(decision.referenced_entities),
        "dominant_signal": decision.dominant_signal,
    }
    try:
        jsonschema.validate(instance=decision_payload, schema=DECISION_JSON_SCHEMA)
    except jsonschema.ValidationError:
        schema_passed = False

    # Gate 3b: Factuality Probe
    valid_ids = {source_ctx.account_id, target_ctx.account_id}
    fact_passed, fact_reason = verify_entity_provenance(decision.referenced_entities, valid_ids)

    # Gate 3c: Policy Gate
    pol_passed, pol_reason = evaluate_policy_rules(
        source_ctx=source_ctx,
        target_ctx=target_ctx,
        decision=decision.decision,
        confidence=float(decision.confidence),
        high_arr_threshold=POLICY_HIGH_ARR_THRESHOLD_USD,
        confidence_floor=POLICY_CONFIDENCE_FLOOR,
    )

    # Gate 3d: Reversibility Check
    rev_passed, rev_reason = check_action_reversibility(
        source_ticket_count=source_ctx.ticket_count,
        target_ticket_count=target_ctx.ticket_count,
        decision=decision.decision,
        max_tickets=max_tickets_for_reversibility,
    )

    violations = tuple(r for r in (fact_reason, pol_reason, rev_reason) if r is not None)

    return ValidationResult(
        schema_passed=schema_passed,
        factuality_passed=fact_passed,
        policy_passed=pol_passed,
        reversibility_passed=rev_passed,
        final_disposition="",
        hitl_queue_reason=None,
        violation_details=violations,
    )


def resolve_disposition(
    decision: AdjudicationDecision,
    validation: ValidationResult,
) -> tuple[str, str, str | None]:
    """Map gate evaluation results and LLM decision into final disposition, action type, and queue reason."""
    if not validation.schema_passed:
        return ("REJECTED_VALIDATION", "NO_OP", "SCHEMA_VIOLATION")

    if not validation.factuality_passed:
        return ("HITL_QUEUED", "NO_OP", "FACTUALITY_FAIL")

    if not validation.policy_passed:
        primary_reason = validation.violation_details[0] if validation.violation_details else "POLICY_VIOLATION"
        return ("HITL_QUEUED", "NO_OP", primary_reason)

    if not validation.reversibility_passed:
        primary_reason = validation.violation_details[0] if validation.violation_details else "ACTION_IRREVERSIBLE"
        return ("HITL_QUEUED", "NO_OP", primary_reason)

    if decision.decision == "MERGE":
        return ("COMMITTED", "MERGE", None)
    if decision.decision == "DISTINCT":
        return ("COMMITTED", "DISTINCT", None)
    if decision.decision == "NEEDS_HUMAN":
        return ("HITL_QUEUED", "NO_OP", "LLM_NEEDS_HUMAN")

    return ("REJECTED", "NO_OP", "UNKNOWN_DECISION")


def commit_governance_actions(
    duckdb_conn: duckdb.DuckDBPyConnection,
    decision: AdjudicationDecision,
    disposition: str,
    action_type: str,
    hitl_reason: str | None,
    validation: ValidationResult,
    dry_run: bool = False,
) -> AuditLogEntry:
    """Execute transactional soft-merges in DuckDB with in-transaction lifecycle checks."""
    if duckdb_conn is None:
        raise InvalidInputError("duckdb_conn cannot be None")

    audit_id = f"aud_{decision.candidate_pair_id}_{int(time.time() * 1000)}"
    timestamp_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    final_disp = disposition
    final_act = action_type
    final_reason = hitl_reason

    if not dry_run:
        try:
            duckdb_conn.execute("BEGIN TRANSACTION")

            # State Guard (Criterion 6): Verify both accounts are active before committing merge
            if final_disp == "COMMITTED" and final_act == "MERGE":
                status_rows = duckdb_conn.execute(
                    "SELECT account_id, account_status FROM accounts WHERE account_id IN (?, ?)",
                    [decision.source_account_id, decision.target_account_id],
                ).fetchall()
                status_map = {row[0]: row[1] for row in status_rows}
                src_status = status_map.get(decision.source_account_id)
                tgt_status = status_map.get(decision.target_account_id)

                if src_status != "active" or tgt_status != "active":
                    final_disp = "HITL_QUEUED"
                    final_act = "NO_OP"
                    final_reason = "LIFECYCLE_CONFLICT"

            if final_disp == "HITL_QUEUED":
                hitl_item = HitlQueueItem(
                    queue_id=f"HITL-{uuid.uuid4().hex[:12].upper()}",
                    candidate_pair_id=decision.candidate_pair_id,
                    queued_at=timestamp_iso,
                    queue_reason=final_reason or "UNKNOWN",
                    source_account_id=decision.source_account_id,
                    target_account_id=decision.target_account_id,
                    recommended_decision=decision.decision,
                    confidence=float(decision.confidence),
                    rationale=decision.rationale,
                )
                enqueue_hitl_ticket(hitl_item)

            duckdb_conn.execute(
                """
                INSERT INTO governance_audit_log (
                    audit_log_id,
                    timestamp,
                    candidate_pair_id,
                    source_account_id,
                    target_account_id,
                    final_disposition,
                    action_type,
                    hitl_queue_reason,
                    schema_passed,
                    factuality_passed,
                    policy_passed,
                    reversibility_passed,
                    execution_latency_ms
                ) VALUES (?, CURRENT_TIMESTAMP, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                [
                    audit_id,
                    decision.candidate_pair_id,
                    decision.source_account_id,
                    decision.target_account_id,
                    final_disp,
                    final_act,
                    final_reason,
                    validation.schema_passed,
                    validation.factuality_passed,
                    validation.policy_passed,
                    validation.reversibility_passed,
                    0,
                ],
            )

            if final_disp == "COMMITTED" and final_act == "MERGE":
                duckdb_conn.execute(
                    """
                    UPDATE accounts
                    SET account_status = 'merged',
                        merged_into_account_id = ?,
                        merged_at = CURRENT_TIMESTAMP,
                        merged_audit_log_id = ?
                    WHERE account_id = ?
                      AND account_status = 'active';
                    """,
                    [decision.source_account_id, audit_id, decision.target_account_id],
                )

            duckdb_conn.execute("COMMIT")
        except Exception as exc:
            try:
                duckdb_conn.execute("ROLLBACK")
            except Exception:
                pass
            logger.error("Governance transaction failed for pair %s: %s", decision.candidate_pair_id, exc)
            raise DatabaseError(f"Database soft-merge failed: {exc}") from exc

        entry = AuditLogEntry(
            audit_log_id=audit_id,
            timestamp=timestamp_iso,
            candidate_pair_id=decision.candidate_pair_id,
            source_account_id=decision.source_account_id,
            target_account_id=decision.target_account_id,
            final_disposition=final_disp,
            action_type=final_act,
            decision=decision.decision,
            confidence=float(decision.confidence),
            dominant_signal=decision.dominant_signal,
            hitl_queue_reason=final_reason,
            schema_passed=validation.schema_passed,
            factuality_passed=validation.factuality_passed,
            policy_passed=validation.policy_passed,
            reversibility_passed=validation.reversibility_passed,
            model_version=decision.model_version,
            prompt_version=decision.prompt_version,
            execution_latency_ms=0,
        )

        # Step 3: Append audit log strictly post-commit
        write_audit_log_entry(entry)
    else:
        entry = AuditLogEntry(
            audit_log_id=audit_id,
            timestamp=timestamp_iso,
            candidate_pair_id=decision.candidate_pair_id,
            source_account_id=decision.source_account_id,
            target_account_id=decision.target_account_id,
            final_disposition=final_disp,
            action_type=final_act,
            decision=decision.decision,
            confidence=float(decision.confidence),
            dominant_signal=decision.dominant_signal,
            hitl_queue_reason=final_reason,
            schema_passed=validation.schema_passed,
            factuality_passed=validation.factuality_passed,
            policy_passed=validation.policy_passed,
            reversibility_passed=validation.reversibility_passed,
            model_version=decision.model_version,
            prompt_version=decision.prompt_version,
            execution_latency_ms=0,
        )

    return entry


def execute_governance_pipeline(
    duckdb_conn: duckdb.DuckDBPyConnection | None = None,
    dry_run: bool = False,
) -> list[AuditLogEntry]:
    """Coordinate Hop 3 execution over all pending decisions using decomposed evaluation, resolution, and commit steps."""
    should_close = False
    conn = duckdb_conn
    if conn is None:
        if not DUCKDB_PATH.exists():
            return []
        conn = duckdb.connect(str(DUCKDB_PATH))
        should_close = True

    try:
        _ensure_governance_schema(conn)

        pending_query = """
            SELECT 
                d.decision_id,
                d.candidate_pair_id,
                d.source_account_id,
                d.target_account_id,
                d.decision,
                d.confidence,
                d.rationale,
                d.referenced_entities,
                d.dominant_signal,
                d.model_version,
                d.prompt_version
            FROM adjudication_decisions d
            LEFT JOIN governance_audit_log g 
                ON d.candidate_pair_id = g.candidate_pair_id
            WHERE g.audit_log_id IS NULL
            ORDER BY d.created_at ASC;
        """
        try:
            records = conn.execute(pending_query).fetchall()
        except Exception:
            records = []

        audit_entries: list[AuditLogEntry] = []

        for row in records:
            (
                decision_id,
                pair_id,
                src_id,
                tgt_id,
                decision_str,
                confidence,
                rationale,
                ref_entities_raw,
                dominant_signal,
                model_version,
                prompt_version,
            ) = row

            ref_entities = _parse_referenced_entities(ref_entities_raw)

            decision_obj = AdjudicationDecision(
                decision_id=str(decision_id),
                candidate_pair_id=str(pair_id),
                source_account_id=str(src_id),
                target_account_id=str(tgt_id),
                decision=str(decision_str),
                confidence=float(confidence),
                rationale=str(rationale),
                referenced_entities=list(ref_entities),
                dominant_signal=str(dominant_signal),
                model_version=str(model_version),
                prompt_version=str(prompt_version),
                retrieval_latency_ms=0,
                inference_latency_ms=0,
                input_tokens=0,
                output_tokens=0,
            )

            src_ctx = fetch_structured_context(conn, src_id)
            tgt_ctx = fetch_structured_context(conn, tgt_id)

            validation = evaluate_decision_gates(decision_obj, src_ctx, tgt_ctx)
            disposition, action_type, hitl_reason = resolve_disposition(decision_obj, validation)

            entry = commit_governance_actions(
                duckdb_conn=conn,
                decision=decision_obj,
                disposition=disposition,
                action_type=action_type,
                hitl_reason=hitl_reason,
                validation=validation,
                dry_run=dry_run,
            )
            audit_entries.append(entry)

        return audit_entries
    finally:
        if should_close and conn is not None:
            conn.close()
