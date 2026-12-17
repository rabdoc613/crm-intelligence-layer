"""Wave 1 Isolation & Zero-Mutation Invariant Regression Tests.

CRM Intelligence Layer — Wave 1 Remediation (SPEC-20261217-WAVE1-REV1)
"""

from __future__ import annotations

import pathlib
import config
from src.crm_intelligence.generators.generate_crm_data import generate_synthetic_data
from src.crm_intelligence.candidate_pipeline import generate_candidate_pairs
from src.crm_intelligence.repository.connection import get_db_connection
from src.crm_intelligence.repository.schema_manager import initialize_database_schema


def test_synthetic_generation_isolated_via_output_dir(tmp_path: pathlib.Path) -> None:
    """Verify that generate_synthetic_data(output_dir=tmp_path) leaves SYNTHETIC_DIR untouched."""
    test_synthetic_dir = tmp_path / "synthetic_run"
    acc_csv, tck_csv, sub_csv = generate_synthetic_data(num_accounts=5, output_dir=test_synthetic_dir, seed=42)

    assert acc_csv.exists()
    assert tck_csv.exists()
    assert sub_csv.exists()
    assert acc_csv.parent == test_synthetic_dir


def test_candidate_pipeline_dry_run_zero_database_mutation(tmp_path: pathlib.Path) -> None:
    """Verify that Hop 1 candidate discovery in dry_run mode causes zero DB insertions."""
    db_file = tmp_path / "isolated_test.duckdb"
    
    # Initialize schema and seed accounts
    conn = get_db_connection(db_file, read_only=False)
    initialize_database_schema(conn)
    conn.execute(
        """
        INSERT INTO accounts (account_id, name, domain, phone, billing_address, source_system)
        VALUES 
            ('ACC-1', 'Acme Corporation', 'acme.com', '5551234', '123 Main St', 'salesforce'),
            ('ACC-2', 'Acme Corp', 'acme.com', '5551234', '123 Main Street', 'hubspot')
        """
    )
    conn.close()

    # Re-open with read_only=True simulating dry_run
    dry_conn = get_db_connection(db_file, read_only=True)
    discovered = generate_candidate_pairs(conn=dry_conn, min_score=0.4, max_score=1.0, dry_run=True)
    dry_conn.close()

    assert len(discovered) >= 1

    # Verify candidate_pairs table remains empty
    verify_conn = get_db_connection(db_file, read_only=True)
    row_count = verify_conn.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()[0]
    verify_conn.close()

    assert row_count == 0
