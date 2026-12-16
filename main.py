"""Unified Production CLI Entry Point for CRM Intelligence Layer.

CRM Intelligence Layer — Phase H4 (Production 3-Hop Pipeline Execution).
"""

from __future__ import annotations

import argparse
import logging
import pathlib
import sys
import duckdb

import config
from src.crm_intelligence.errors import CrmIntelligenceError
from src.crm_intelligence.orchestrator import run_full_pipeline

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-16"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261216-H4"
# ─────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("main")


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for production pipeline execution."""
    parser = argparse.ArgumentParser(
        description="CRM Intelligence Layer — Production End-to-End Orchestrator"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate execution without modifying DuckDB tables or writing audit logs.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable detailed debug logging.",
    )
    parser.add_argument(
        "--db-path",
        type=pathlib.Path,
        default=config.DUCKDB_PATH,
        help="Path to DuckDB database file (defaults to config.DUCKDB_PATH).",
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=0.0,
        help="Minimum composite candidate score to include.",
    )
    parser.add_argument(
        "--max-score",
        type=float,
        default=1.0,
        help="Maximum composite candidate score to include.",
    )
    return parser.parse_args(args)


def main(argv: list[str] | None = None) -> int:
    """CLI execution entry point implementing IFC-003 exit code taxonomy.

    Returns:
        0: SUCCESS (Full pipeline executed cleanly)
        1: WARNING (Zero candidate pairs processed)
        2: FATAL ERROR (Unrecoverable orchestration or database error)
    """
    args = parse_args(argv)

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.setLevel(logging.DEBUG)

    logger.info("Initializing CRM Intelligence Layer Orchestrator (dry_run=%s)...", args.dry_run)

    try:
        conn = duckdb.connect(str(args.db_path))
        summary = run_full_pipeline(
            duckdb_conn=conn,
            dry_run=args.dry_run,
            min_score=args.min_score,
            max_score=args.max_score,
        )

        print("\n" + "=" * 60)
        print("CRM INTELLIGENCE LAYER — PIPELINE EXECUTION SUMMARY")
        print("=" * 60)
        print(f"Total Candidates Discovered: {summary.total_candidates_discovered}")
        print(f"  - Auto-Pass Bypassed:      {summary.auto_pass_bypassed}")
        print(f"  - Auto-Reject Bypassed:    {summary.auto_reject_bypassed}")
        print(f"  - Ambiguous Adjudicated:   {summary.ambiguous_adjudicated}")
        print(f"Final Dispositions:")
        print(f"  - Total Committed Merges:  {summary.total_committed}")
        print(f"  - Total HITL Queued:       {summary.total_hitl_queued}")
        print(f"  - Validation Rejected:     {summary.total_rejected_validation}")
        print(f"Audit Entries Written:       {summary.audit_entries_written}")
        print(f"Total Execution Duration:    {summary.total_execution_ms} ms")
        print("=" * 60 + "\n")

        if summary.total_candidates_discovered == 0:
            logger.warning("Pipeline completed with 0 candidate pairs discovered.")
            return 1

        logger.info("Pipeline execution completed successfully.")
        return 0

    except CrmIntelligenceError as err:
        logger.error("CRM Intelligence Layer operational error: %s", err)
        return err.exit_code
    except Exception as exc:
        logger.exception("Fatal unhandled exception in main runner: %s", exc)
        return 2


if __name__ == "__main__":
    sys.exit(main())
