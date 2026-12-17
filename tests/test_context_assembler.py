"""Seam tests for context_assembler.py."""

from __future__ import annotations

from unittest.mock import MagicMock
import duckdb
import pytest

from src.crm_intelligence.context_assembler import (
    assemble_hybrid_context,
    fetch_structured_context,
)
from src.crm_intelligence.errors import InvalidInputError
from src.crm_intelligence.schemas import TextChunk


@pytest.fixture
def mock_duckdb() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE accounts (
            account_id VARCHAR, name VARCHAR, domain VARCHAR, phone VARCHAR,
            billing_address VARCHAR, industry VARCHAR, country VARCHAR, source_system VARCHAR
        );
        CREATE TABLE tickets (
            ticket_id VARCHAR, account_id VARCHAR, description VARCHAR, contact_email VARCHAR
        );
        CREATE TABLE subscriptions (
            subscription_id VARCHAR, account_id VARCHAR, mrr_cents BIGINT, status VARCHAR
        );
        """
    )
    conn.execute(
        "INSERT INTO accounts VALUES ('ACC-1', 'Acme Corp', 'acme.com', '555-0100', '123 Main St', 'SaaS', 'US', 'Salesforce')"
    )
    conn.execute(
        "INSERT INTO accounts VALUES ('ACC-2', 'Acme Inc', 'acme.com', '555-0100', '123 Main St', 'SaaS', 'CA', 'HubSpot')"
    )
    conn.execute(
        "INSERT INTO accounts VALUES ('ACC-3', 'Acme NullCountry', 'acme.com', '555-0100', '123 Main St', 'SaaS', NULL, 'HubSpot')"
    )
    conn.execute(
        "INSERT INTO tickets VALUES ('TCK-1', 'ACC-1', 'Login failure', 'user@acme.com')"
    )
    conn.execute(
        "INSERT INTO subscriptions VALUES ('SUB-1', 'ACC-1', 125000, 'active')"
    )
    return conn


def test_fetch_structured_context_success(mock_duckdb: duckdb.DuckDBPyConnection) -> None:
    ctx = fetch_structured_context(mock_duckdb, "ACC-1")
    assert ctx.account_id == "ACC-1"
    assert ctx.name == "Acme Corp"
    assert ctx.ticket_count == 1
    assert ctx.contact_email_domains == ("acme.com",)
    assert ctx.active_mrr_usd == pytest.approx(1250.00)
    assert ctx.billing_country == "US"


def test_fetch_structured_context_projects_country(mock_duckdb: duckdb.DuckDBPyConnection) -> None:
    ctx = fetch_structured_context(mock_duckdb, "ACC-2")
    assert ctx.billing_country == "CA"


def test_fetch_structured_context_null_country_handles_gracefully(mock_duckdb: duckdb.DuckDBPyConnection) -> None:
    ctx = fetch_structured_context(mock_duckdb, "ACC-3")
    assert ctx.billing_country is None


def test_fetch_structured_context_null_conn_raises() -> None:
    with pytest.raises(InvalidInputError, match="Connection handle cannot be None"):
        fetch_structured_context(None, "ACC-1")  # type: ignore[arg-type]


def test_fetch_structured_context_missing_account_raises(mock_duckdb: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(InvalidInputError, match="not found in database"):
        fetch_structured_context(mock_duckdb, "NON_EXISTENT")


def test_fetch_structured_context_empty_id_raises(mock_duckdb: duckdb.DuckDBPyConnection) -> None:
    with pytest.raises(InvalidInputError, match="must be a non-empty string"):
        fetch_structured_context(mock_duckdb, "   ")


def test_assemble_hybrid_context_with_chunks(mock_duckdb: duckdb.DuckDBPyConnection) -> None:
    mock_collection = MagicMock()
    mock_collection.query.return_value = {
        "ids": [["chk-1"]],
        "documents": [["Relevant support note"]],
        "metadatas": [[{"source_type": "ticket_body", "source_id": "T1", "account_id": "ACC-1", "chunk_index": 0}]],
    }

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            "src.crm_intelligence.vector_store.generate_embedding",
            lambda text: [0.1, 0.2, 0.3],
        )
        payload = assemble_hybrid_context(
            duckdb_conn=mock_duckdb,
            collection=mock_collection,
            pair_id="PAIR-001",
            source_id="ACC-1",
            target_id="ACC-2",
        )

    assert payload.candidate_pair_id == "PAIR-001"
    assert payload.source_account.name == "Acme Corp"
    assert payload.target_account.name == "Acme Inc"
    assert payload.source_account.billing_country == "US"
    assert payload.target_account.billing_country == "CA"
    assert len(payload.retrieved_chunks) == 1
    assert payload.retrieved_chunks[0].chunk_id == "chk-1"


def test_fetch_structured_context_real_schema_cross_region_seam() -> None:
    """Verify context_assembler against the topological DDL runner feeding policy_gate."""
    from src.crm_intelligence.policy_gate import evaluate_policy_rules
    from src.crm_intelligence.repository.schema_manager import initialize_database_schema

    conn = duckdb.connect(":memory:")
    initialize_database_schema(conn)

    conn.execute(
        """
        INSERT INTO accounts (account_id, name, domain, country, source_system)
        VALUES ('ACC-US', 'Acme US', 'acme.com', 'US', 'Salesforce'),
               ('ACC-CA', 'Acme Canada', 'acme.com', 'CA', 'HubSpot')
        """
    )

    src_ctx = fetch_structured_context(conn, "ACC-US")
    tgt_ctx = fetch_structured_context(conn, "ACC-CA")

    assert src_ctx.billing_country == "US"
    assert tgt_ctx.billing_country == "CA"

    passed, reason = evaluate_policy_rules(src_ctx, tgt_ctx, "MERGE", 0.95)
    assert passed is False
    assert reason == "POLICY_CROSS_REGION"
    conn.close()
