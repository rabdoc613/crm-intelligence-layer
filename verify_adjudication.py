"""Stage 2: CLI Verification Probe for Hop 2 Adjudication Pipeline.

Exit Codes:
  0: Success — Hop 2 pipeline executed successfully; adjudication decisions generated and stored.
  1: Warning — Zero ambiguous candidate pairs found to adjudicate.
  2: Fatal Error — Unrecoverable system, Ollama, ChromaDB, or SQL failure.
"""

from __future__ import annotations

import argparse
import sys

from src.crm_intelligence.adjudication_pipeline import execute_adjudication_pipeline
from src.crm_intelligence.db import get_connection

__version__ = "1.0.0"
__canonical__ = True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options for Hop 2 adjudication verification."""
    parser = argparse.ArgumentParser(
        description="Verify CRM Intelligence Layer — Phase H2 Adjudication Pipeline."
    )
    parser.add_argument(
        "--min-score",
        type=float,
        default=0.40,
        help="Lower bound for ambiguous candidate pair composite score (default: 0.40)",
    )
    parser.add_argument(
        "--max-score",
        type=float,
        default=0.95,
        help="Upper bound for ambiguous candidate pair composite score (default: 0.95)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Hop 2 adjudication verification."""
    args = parse_args(argv)
    print("─── Running Hop 2 Local LLM Adjudication Verification Probe ───")

    try:
        conn = get_connection()
        decisions = execute_adjudication_pipeline(
            duckdb_conn=conn,
            min_composite_score=args.min_score,
            max_composite_score=args.max_score,
        )

        if not decisions:
            print("[WARN] Zero ambiguous candidate pairs available for adjudication.")
            return 1

        print(f"[PASS] Successfully adjudicated {len(decisions)} candidate pairs.")
        for dec in decisions[:3]:
            print(
                f"       Pair: {dec.candidate_pair_id} | Decision: {dec.decision} "
                f"| Confidence: {dec.confidence:.2f} | Signal: {dec.dominant_signal}"
            )
        return 0

    except Exception as exc:
        print(f"[FATAL ERROR] Hop 2 Adjudication Pipeline failed: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
