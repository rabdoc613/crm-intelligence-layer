"""Hop 3 Governance Pipeline Coordinator & Governed Transaction Engine.

CRM Intelligence Layer — Phase H3.
"""

from __future__ import annotations

import datetime
import json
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
from src.crm_intelligence.errors import DatabaseError, GovernanceError
from src.crm_intelligence.factuality_probe import verify_entity_provenance
from src.crm_intelligence.policy_gate import evaluate_policy_rules
from src.crm_intelligence.reversibility import check_action_reversibility
from src.crm_intelligence.schemas import (
    DECISION_JSON_SCHEMA,
    AuditLogEntry,
    HitlQueueItem,
    ValidationResult,
)

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-15"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261215-H3"
# ─────────────────────────────────────────────────────────────


_WRAPPER_CHARS: str = "[](){}'" + '"' + " "


def _parse_referenced_entities(raw: object) -> tuple[str, ...]:
    """Normalize a stored referenced_entities value into a tuple of ID strings.

    Accepts list/tuple, JSON array text, or Python-repr-style text.
    Fails closed: None, empty, or unparseable input returns () so Gate 3b rejects it.
    """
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
            # Fallback embedded DDL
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


def execute_governance_pipeline(
    duckdb_conn: duckdb.DuckDBPyConnection | None = None,
    dry_run: bool = False,
) -> list[AuditLogEntry]:
    """Orchestrate four-gate validation, write audit records, enqueue HITL tickets, and execute atomic DuckDB commits.

    Args:
        duckdb_conn: Optional open DuckDB connection. If None, connects to config.DUCKDB_PATH.

    Returns:
        List of AuditLogEntry records generated during the governance run.

    Raises:
        DatabaseError: On unrecoverable SQL query or transaction failure.
        GovernanceError: On validation or filesystem failure.
    """
    should_close = False
    conn = duckdb_conn
    if conn is None:
        if not DUCKDB_PATH.exists():
            return []
        conn = duckdb.connect(str(DUCKDB_PATH))
        should_close = True

    try:
        _ensure_governance_schema(conn)

        # Query pending unadjudicated or un-audited decisions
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
            start_ns = time.perf_counter_ns()
            (
                decision_id,
                pair_id,
                src_id,
                tgt_id,
                decision,
                confidence,
                rationale,
                ref_entities_raw,
                dominant_signal,
                model_version,
                prompt_version,
            ) = row

            ref_entities = _parse_referenced_entities(ref_entities_raw)

            # Fetch account relational facts
            src_ctx = fetch_structured_context(conn, src_id)
            tgt_ctx = fetch_structured_context(conn, tgt_id)

            # Gate 3a: Schema Verification
            schema_passed = True
            decision_payload = {
                "decision": decision,
                "confidence": float(confidence),
                "rationale": rationale,
                "referenced_entities": list(ref_entities),
                "dominant_signal": dominant_signal,
            }
            try:
                jsonschema.validate(instance=decision_payload, schema=DECISION_JSON_SCHEMA)
            except jsonschema.ValidationError:
                schema_passed = False

            # Gate 3b: Factuality Probe
            valid_ids = {src_id, tgt_id}
            factuality_passed, fact_reason = verify_entity_provenance(ref_entities, valid_ids)

            # Gate 3c: Policy Gate
            policy_passed, policy_reason = evaluate_policy_rules(
                source_ctx=src_ctx,
                target_ctx=tgt_ctx,
                decision=decision,
                confidence=float(confidence),
                high_arr_threshold=POLICY_HIGH_ARR_THRESHOLD_USD,
                confidence_floor=POLICY_CONFIDENCE_FLOOR,
            )

            # Gate 3d: Reversibility Check
            reversibility_passed, rev_reason = check_action_reversibility(
                source_ticket_count=src_ctx.ticket_count,
                target_ticket_count=tgt_ctx.ticket_count,
                decision=decision,
                max_tickets=REVERSIBILITY_MAX_TICKETS,
            )

            # Evaluate Disposition & HITL Reason
            final_disposition = "COMMITTED"
            hitl_queue_reason: str | None = None
            action_type = "NO_OP"

            if not schema_passed:
                final_disposition = "REJECTED_VALIDATION"
                hitl_queue_reason = "SCHEMA_VIOLATION"
            elif not factuality_passed:
                final_disposition = "REJECTED_VALIDATION"
                hitl_queue_reason = "FACTUALITY_FAIL"
            elif not policy_passed:
                final_disposition = "HITL_QUEUED"
                hitl_queue_reason = policy_reason
            elif not reversibility_passed:
                final_disposition = "HITL_QUEUED"
                hitl_queue_reason = rev_reason
            else:
                if decision == "MERGE":
                    action_type = "MERGE"
                elif decision == "DISTINCT":
                    action_type = "DISTINCT"

            elapsed_ms = int((time.perf_counter_ns() - start_ns) / 1_000_000)
            audit_id = f"AUD-{uuid.uuid4().hex[:12].upper()}"
            timestamp_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

            audit_entry = AuditLogEntry(
                audit_log_id=audit_id,
                timestamp=timestamp_iso,
                candidate_pair_id=pair_id,
                source_account_id=src_id,
                target_account_id=tgt_id,
                final_disposition=final_disposition,
                action_type=action_type,
                decision=decision,
                confidence=float(confidence),
                dominant_signal=dominant_signal,
                hitl_queue_reason=hitl_queue_reason,
                schema_passed=schema_passed,
                factuality_passed=factuality_passed,
                policy_passed=policy_passed,
                reversibility_passed=reversibility_passed,
                model_version=model_version,
                prompt_version=prompt_version,
                execution_latency_ms=elapsed_ms,
            )

            # Stage 3: Write audit entry and enqueue HITL if applicable (bypassed on dry_run)
            if not dry_run:
                write_audit_log_entry(audit_entry)

                if final_disposition in ("HITL_QUEUED", "REJECTED_VALIDATION"):
                    hitl_item = HitlQueueItem(
                        queue_id=f"HITL-{uuid.uuid4().hex[:12].upper()}",
                        candidate_pair_id=pair_id,
                        queued_at=timestamp_iso,
                        queue_reason=hitl_queue_reason or "UNKNOWN",
                        source_account_id=src_id,
                        target_account_id=tgt_id,
                        recommended_decision=decision,
                        confidence=float(confidence),
                        rationale=rationale,
                    )
                    enqueue_hitl_ticket(hitl_item)

            # Stage 4: Atomic Governed Database Commit (bypassed on dry_run)
            if dry_run:
                audit_entries.append(audit_entry)
                continue
            try:
                conn.execute("BEGIN TRANSACTION;")
                # Insert governance audit row
                conn.execute(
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
                        pair_id,
                        src_id,
                        tgt_id,
                        final_disposition,
                        action_type,
                        hitl_queue_reason,
                        schema_passed,
                        factuality_passed,
                        policy_passed,
                        reversibility_passed,
                        elapsed_ms,
                    ],
                )

                # Soft-merge account update if committed MERGE
                if final_disposition == "COMMITTED" and action_type == "MERGE":
                    conn.execute(
                        """
                        UPDATE accounts
                        SET account_status = 'merged',
                            merged_into_account_id = ?,
                            merged_at = CURRENT_TIMESTAMP,
                            merged_audit_log_id = ?
                        WHERE account_id = ?;
                        """,
                        [src_id, audit_id, tgt_id],
                    )

                conn.execute("COMMIT;")
            except Exception as exc:
                conn.execute("ROLLBACK;")
                raise DatabaseError(f"Governance transaction rollback on pair {pair_id}: {exc}") from exc

            audit_entries.append(audit_entry)

        return audit_entries
    finally:
        if should_close and conn is not None:
            conn.close()
