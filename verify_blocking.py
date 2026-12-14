"""CLI verification probe for Phase H1 blocking and candidate generation."""

from __future__ import annotations

import sys
from src.crm_intelligence.candidate_pipeline import generate_candidate_pairs
from src.crm_intelligence.errors import DatabaseError

__version__ = "1.1.0"
__canonical__ = True


def main() -> int:
    """Run candidate pair generation probe and report results.

    Returns:
        0 on success (>= 1 pair generated).
        1 on zero candidate pairs found.
        2 on database or fatal error.
    """
    print("─── RySD CRM Intelligence Layer: Phase H1 Blocking Probe ───")
    try:
        pairs = generate_candidate_pairs()
        count = len(pairs)
        print(f"Candidate pairs discovered: {count}")
        if count == 0:
            print("WARNING: Zero candidate pairs found above score threshold.")
            return 1

        # Surface highest-confidence candidate pairs first
        sorted_pairs = sorted(pairs, key=lambda p: p.composite_score, reverse=True)
        for idx, p in enumerate(sorted_pairs[:5], start=1):
            print(
                f"  [{idx}] {p.source_account_id} <-> {p.target_account_id} "
                f"| score: {p.composite_score:.4f} | blocks: {p.block_type}"
            )

        print("Phase H1 blocking and candidate pairing verified successfully.")
        return 0

    except DatabaseError as dberr:
        print(f"DATABASE ERROR: {dberr}", file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"FATAL ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())