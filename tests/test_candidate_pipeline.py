"""Integration and seam verification tests for Hop 1 candidate pipeline."""

from __future__ import annotations

import duckdb
from src.crm_intelligence.candidate_pipeline import generate_candidate_pairs


def test_candidate_pipeline_execution_in_memory() -> None:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE accounts (
            account_id VARCHAR PRIMARY KEY,
            account_name VARCHAR NOT NULL,
            domain VARCHAR,
            phone VARCHAR,
            billing_address_1 VARCHAR,
            billing_postal_code VARCHAR,
            account_status VARCHAR,
            source VARCHAR
        );
        INSERT INTO accounts VALUES
            ('ACC-1', 'Acme Corp', 'acme.com', '555-019-2834', '123 Main St', '94105', 'active', 'crm'),
            ('ACC-2', 'Acme Corporation, Inc.', 'acme.com', '555-019-2834', '123 Main Street', '94105', 'active', 'crm'),
            ('ACC-3', 'Globex International', 'globex.io', '555-827-1920', '456 Market St', '94102', 'active', 'crm');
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
    stored = conn.execute("SELECT COUNT(*) FROM candidate_pairs").fetchone()[0]
    assert stored == 1


def test_reflexive_deduplication() -> None:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE accounts (
            account_id VARCHAR PRIMARY KEY,
            account_name VARCHAR NOT NULL,
            domain VARCHAR,
            phone VARCHAR,
            billing_address_1 VARCHAR,
            billing_postal_code VARCHAR,
            account_status VARCHAR,
            source VARCHAR
        );
        INSERT INTO accounts VALUES
            ('ACC-1', 'Wayne Enterprises', 'wayne.com', '555-111-2222', '100 Gotham Way', '10001', 'active', 'crm'),
            ('ACC-2', 'Wayne Enterprises LLC', 'wayne.com', '555-111-2222', '100 Gotham Way', '10001', 'active', 'crm');
        """
    )
    pairs = generate_candidate_pairs(conn=conn, min_score=0.50)
    assert len(pairs) == 1
    assert pairs[0].source_account_id == "ACC-1"
    assert pairs[0].target_account_id == "ACC-2"
