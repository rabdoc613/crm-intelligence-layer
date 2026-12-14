-- DDL Schema for Phase H2 Adjudication Decisions
CREATE TABLE IF NOT EXISTS adjudication_decisions (
    decision_id VARCHAR PRIMARY KEY,
    candidate_pair_id VARCHAR NOT NULL,
    source_account_id VARCHAR NOT NULL,
    target_account_id VARCHAR NOT NULL,
    decision VARCHAR NOT NULL,              -- 'MERGE' | 'DISTINCT' | 'NEEDS_HUMAN'
    confidence DOUBLE NOT NULL,             -- Bounded [0.0, 1.0]
    rationale VARCHAR NOT NULL,             -- <= 500 characters
    referenced_entities VARCHAR NOT NULL,   -- Comma-separated list of account IDs
    dominant_signal VARCHAR NOT NULL,       -- 'domain' | 'name' | 'address' | 'ein' | 'ticket_overlap' | 'billing_entity' | 'context_chunks'
    model_version VARCHAR NOT NULL,
    prompt_version VARCHAR NOT NULL,
    retrieval_latency_ms INTEGER NOT NULL,
    inference_latency_ms INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (candidate_pair_id) REFERENCES candidate_pairs(pair_id),
    FOREIGN KEY (source_account_id) REFERENCES accounts(account_id),
    FOREIGN KEY (target_account_id) REFERENCES accounts(account_id)
);
