
-- DDL Schema for Phase H3 Governance Tracking and Account State
-- CRM Intelligence Layer — Phase H3

ALTER TABLE accounts ADD COLUMN IF NOT EXISTS account_status VARCHAR DEFAULT 'active';
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS merged_into_account_id VARCHAR;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS merged_at TIMESTAMP;
ALTER TABLE accounts ADD COLUMN IF NOT EXISTS merged_audit_log_id VARCHAR;

CREATE TABLE IF NOT EXISTS governance_audit_log (
    audit_log_id VARCHAR PRIMARY KEY,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    candidate_pair_id VARCHAR NOT NULL,
    source_account_id VARCHAR NOT NULL,
    target_account_id VARCHAR NOT NULL,
    final_disposition VARCHAR NOT NULL,    -- 'COMMITTED' | 'HITL_QUEUED' | 'REJECTED_VALIDATION'
    action_type VARCHAR NOT NULL,          -- 'MERGE' | 'DISTINCT' | 'NO_OP'
    hitl_queue_reason VARCHAR,             -- 'SCHEMA_VIOLATION' | 'FACTUALITY_FAIL' | 'POLICY_HIGH_ARR' | 'POLICY_CROSS_REGION' | 'LOW_CONFIDENCE' | 'IRREVERSIBLE_ACTION' | 'LLM_NEEDS_HUMAN'
    schema_passed BOOLEAN NOT NULL,
    factuality_passed BOOLEAN NOT NULL,
    policy_passed BOOLEAN NOT NULL,
    reversibility_passed BOOLEAN NOT NULL,
    execution_latency_ms INTEGER NOT NULL,
    FOREIGN KEY (candidate_pair_id) REFERENCES candidate_pairs(pair_id),
    FOREIGN KEY (source_account_id) REFERENCES accounts(account_id),
    FOREIGN KEY (target_account_id) REFERENCES accounts(account_id)
);
