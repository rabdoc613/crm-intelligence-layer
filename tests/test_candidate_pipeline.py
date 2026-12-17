"""Integration and seam verification tests for Hop 1 candidate pipeline.

CRM Intelligence Layer — Wave 3 Remediation (SPEC-20261217-WAVE3-REV1)
"""

from __future__ import annotations

import duckdb
from src.crm_intelligence.candidate_pipeline import generate_candidate_pairs
from src.crm_intelligence.repository.schema_manager import initialize_database_schema


def test_candidate_pipeline_execution_in_memory() -> None:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE accounts (
            account_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            domain VARCHAR,
            normalized_domain VARCHAR,
            industry VARCHAR,
            country VARCHAR,
            phone VARCHAR,
            billing_address VARCHAR,
            created_at TIMESTAMP,
            is_active BOOLEAN DEFAULT TRUE,
            source_system VARCHAR NOT NULL,
            external_id VARCHAR,
            metadata JSON
        );
        INSERT INTO accounts (account_id, name, domain, phone, billing_address, is_active, source_system) VALUES
            ('ACC-1', 'Acme Corp', 'acme.com', '555-019-2834', '123 Main St, San Francisco, CA 94105', TRUE, 'crm'),
            ('ACC-2', 'Acme Corporation, Inc.', 'acme.com', '555-019-2834', '123 Main Street, SF, CA 94105', TRUE, 'crm'),
            ('ACC-3', 'Globex International', 'globex.io', '555-827-1920', '456 Market St, San Francisco, CA 94102', TRUE, 'crm');
        """
    )

    pairs = generate_candidate_pairs(conn=conn, min_score=0.65)
    assert len(pairs) == 1
    pair = pairs[0]
    assert pair.source_account_id == "ACC-1"
    assert pair.target_account_id == "ACC-2"
    assert pair.exact_domain_match is True
    assert pair.exact_phone_match is True
    assert pair.composite_score >= 0.85

    # Verify table write
    row = conn.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()
    assert row is not None
    assert row[0] == 1


def test_reflexive_deduplication() -> None:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE accounts (
            account_id VARCHAR PRIMARY KEY,
            name VARCHAR NOT NULL,
            domain VARCHAR,
            normalized_domain VARCHAR,
            industry VARCHAR,
            country VARCHAR,
            phone VARCHAR,
            billing_address VARCHAR,
            created_at TIMESTAMP,
            is_active BOOLEAN DEFAULT TRUE,
            source_system VARCHAR NOT NULL,
            external_id VARCHAR,
            metadata JSON
        );
        INSERT INTO accounts (account_id, name, domain, phone, billing_address, is_active, source_system) VALUES
            ('ACC-1', 'Wayne Enterprises', 'wayne.com', '555-111-2222', '100 Gotham Way, Gotham, NY 10001', TRUE, 'crm'),
            ('ACC-2', 'Wayne Enterprises LLC', 'wayne.com', '555-111-2222', '100 Gotham Way, Gotham, NY 10001', TRUE, 'crm');
        """
    )
    pairs = generate_candidate_pairs(conn=conn, min_score=0.50)
    assert len(pairs) == 1
    assert pairs[0].source_account_id == "ACC-1"
    assert pairs[0].target_account_id == "ACC-2"


def test_generate_candidate_pairs_excludes_merged_accounts() -> None:
    """Verifies that soft-merged accounts produce zero candidate pairs (DEF-007)."""
    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)

    conn.execute(
        """
        INSERT INTO accounts (account_id, name, domain, source_system, account_status, merged_into_account_id) VALUES
            ('ACC-1', 'Acme Active', 'acme.com', 'Salesforce', 'active', NULL),
            ('ACC-2', 'Acme Active Two', 'acme.com', 'HubSpot', 'active', NULL),
            ('ACC-3', 'Acme Merged', 'acme.com', 'Salesforce', 'merged', 'ACC-1');
        """
    )

    pairs = generate_candidate_pairs(conn=conn, min_score=0.50)
    assert len(pairs) == 1
    assert pairs[0].source_account_id == "ACC-1"
    assert pairs[0].target_account_id == "ACC-2"
    for p in pairs:
        assert p.source_account_id != "ACC-3"
        assert p.target_account_id != "ACC-3"
    conn.close()
