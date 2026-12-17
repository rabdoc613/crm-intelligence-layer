"""Seam tests for adjudication_pipeline.py."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
import duckdb
import pytest

from src.crm_intelligence.adjudication_pipeline import execute_adjudication_pipeline
from src.crm_intelligence.errors import DatabaseError
from src.crm_intelligence.schemas import AdjudicationDecision


@pytest.fixture
def populated_pipeline_db() -> duckdb.DuckDBPyConnection:
    conn = duckdb.connect(":memory:")
    conn.execute(
        """
        CREATE TABLE accounts (
            account_id VARCHAR PRIMARY KEY, name VARCHAR, domain VARCHAR, phone VARCHAR,
            billing_address VARCHAR, industry VARCHAR, country VARCHAR, source_system VARCHAR, metadata VARCHAR
        );
        CREATE TABLE tickets (
            ticket_id VARCHAR PRIMARY KEY, account_id VARCHAR, description VARCHAR, contact_email VARCHAR
        );
        CREATE TABLE subscriptions (
            subscription_id VARCHAR PRIMARY KEY, account_id VARCHAR, mrr_cents BIGINT, status VARCHAR
        );
        CREATE TABLE candidate_pairs (
            pair_id VARCHAR PRIMARY KEY, source_account_id VARCHAR, target_account_id VARCHAR,
            block_type VARCHAR, composite_score DOUBLE, created_at TIMESTAMP
        );
        """
    )
    conn.execute("INSERT INTO accounts VALUES ('A1', 'Alpha Corp', 'alpha.com', NULL, NULL, 'Tech', 'US', 'crm', NULL)")
    conn.execute("INSERT INTO accounts VALUES ('A2', 'Alpha Inc', 'alpha.com', NULL, NULL, 'Tech', 'US', 'crm', NULL)")
    conn.execute("INSERT INTO candidate_pairs VALUES ('P1', 'A1', 'A2', 'domain', 0.75, CURRENT_TIMESTAMP)")
    conn.execute("INSERT INTO candidate_pairs VALUES ('P2', 'A1', 'A2', 'domain', 0.20, CURRENT_TIMESTAMP)")  # Out of bounds
    return conn


@patch("src.crm_intelligence.adjudication_pipeline.initialize_vector_store")
@patch("src.crm_intelligence.adjudication_pipeline.populate_vector_store")
@patch("src.crm_intelligence.adjudication_pipeline.adjudicate_candidate_pair")
def test_execute_adjudication_pipeline_success(
    mock_adjudicate: MagicMock,
    mock_pop: MagicMock,
    mock_init_vs: MagicMock,
    populated_pipeline_db: duckdb.DuckDBPyConnection,
) -> None:
    mock_decision = AdjudicationDecision(
        decision_id="adj_P1_123",
        candidate_pair_id="P1",
        source_account_id="A1",
        target_account_id="A2",
        decision="MERGE",
        confidence=0.92,
        rationale="Exact domain match.",
        referenced_entities=("A1", "A2"),
        dominant_signal="domain",
        model_version="llama3.2:3b",
        prompt_version="1.0.0",
        retrieval_latency_ms=10,
        inference_latency_ms=120,
        input_tokens=150,
        output_tokens=45,
    )
    mock_adjudicate.return_value = mock_decision

    decisions = execute_adjudication_pipeline(
        duckdb_conn=populated_pipeline_db,
        min_composite_score=0.40,
        max_composite_score=0.95,
    )

    assert len(decisions) == 1
    assert decisions[0].decision == "MERGE"

    stored = populated_pipeline_db.execute(
        "SELECT decision, confidence, dominant_signal FROM adjudication_decisions WHERE candidate_pair_id = 'P1'"
    ).fetchone()
    assert stored is not None
    assert stored[0] == "MERGE"
    assert stored[1] == pytest.approx(0.92)


def test_execute_adjudication_pipeline_schema_failure_raises() -> None:
    empty_conn = duckdb.connect(":memory:")
    with pytest.raises(DatabaseError, match="Failed to initialize adjudication schema"):
        execute_adjudication_pipeline(duckdb_conn=empty_conn)


def test_execute_adjudication_pipeline_query_failure_raises() -> None:
    conn = duckdb.connect(":memory:")
    # Provide required primary keys so DDL schema init succeeds
    conn.execute("CREATE TABLE accounts (account_id VARCHAR PRIMARY KEY);")
    conn.execute("CREATE TABLE candidate_pairs (pair_id VARCHAR PRIMARY KEY);")

    # Omitting composite_score/source_account_id causes Step 2 query to fail as intended
    with pytest.raises(DatabaseError, match="Failed to query candidate_pairs"):
        execute_adjudication_pipeline(duckdb_conn=conn)
