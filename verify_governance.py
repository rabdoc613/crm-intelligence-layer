"""CLI Verification Probe for Hop 3 Governance Pipeline (IFC-003).

CRM Intelligence Layer — Phase H3.
"""

from __future__ import annotations

import argparse
import sys
import duckdb

from config import DUCKDB_PATH
from src.crm_intelligence.governance_pipeline import execute_governance_pipeline

# ── VERSION METADATA ──────────────────────────────────────────
__version__: str = "1.0.0"
__last_modified__: str = "2026-12-15"
__canonical__: bool = True
__spec_version__: str = "SPEC-20261215-H3"
# ─────────────────────────────────────────────────────────────


def parse_args(args: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for Hop 3 verification probe."""
    parser = argparse.ArgumentParser(
        description="Verify and execute Hop 3 Deterministic Governance Pipeline."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simulate validation gates without writing audit logs or database updates.",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print verbose gate outputs and execution metrics.",
    )
    return parser.parse_args(args)


def main() -> int:
    """Execute Hop 3 CLI governance verification probe.

    Exit codes:
      0 = SUCCESS: Hop 3 governance pipeline completed cleanly; all decisions validated.
      1 = WARNING: Zero pending decisions available for governance processing.
      2 = FATAL ERROR: Unrecoverable database, validation, or filesystem exception.
    """
    args = parse_args()
    try:
        if not DUCKDB_PATH.exists():
            if args.verbose:
                print(f"[!] DuckDB database not found at {DUCKDB_PATH}. Zero records to process.")
            return 1

        conn = duckdb.connect(str(DUCKDB_PATH))
        entries = execute_governance_pipeline(conn, dry_run=args.dry_run)
        conn.close()

        if not entries:
            if args.verbose:
                print("[!] Zero pending decisions required governance processing.")
            return 1

        committed_count = sum(1 for e in entries if e.final_disposition == "COMMITTED")
        hitl_count = sum(1 for e in entries if e.final_disposition == "HITL_QUEUED")
        rejected_count = sum(1 for e in entries if e.final_disposition == "REJECTED_VALIDATION")

        print("=== Hop 3 Governance Pipeline Execution Summary ===")
        print(f"Total Processed:     {len(entries)}")
        print(f"Committed:           {committed_count}")
        print(f"HITL Queued:         {hitl_count}")
        print(f"Rejected Validation: {rejected_count}")

        if args.verbose:
            for entry in entries:
                print(
                    f"[{entry.final_disposition}] Pair: {entry.candidate_pair_id} "
                    f"Action: {entry.action_type} Reason: {entry.hitl_queue_reason} "
                    f"Latency: {entry.execution_latency_ms}ms"
                )

        return 0
    except Exception as exc:
        print(f"[x] FATAL ERROR during governance pipeline execution: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
