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