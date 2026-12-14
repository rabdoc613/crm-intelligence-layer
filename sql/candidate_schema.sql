-- DDL Schema for Phase H1 Candidate Pairs Storage
CREATE TABLE IF NOT EXISTS candidate_pairs (
    pair_id VARCHAR PRIMARY KEY,
    source_account_id VARCHAR NOT NULL,
    target_account_id VARCHAR NOT NULL,
    block_type VARCHAR NOT NULL,
    name_similarity DOUBLE NOT NULL,
    address_similarity DOUBLE NOT NULL,
    exact_domain_match BOOLEAN NOT NULL,
    exact_phone_match BOOLEAN NOT NULL,
    composite_score DOUBLE NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (source_account_id) REFERENCES accounts(account_id),
    FOREIGN KEY (target_account_id) REFERENCES accounts(account_id)
);
