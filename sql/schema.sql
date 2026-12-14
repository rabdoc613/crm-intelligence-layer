-- DDL Schema for CRM Intelligence Layer Baseline Estate

CREATE TABLE IF NOT EXISTS accounts (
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

CREATE TABLE IF NOT EXISTS tickets (
    ticket_id VARCHAR PRIMARY KEY,
    account_id VARCHAR,
    subject VARCHAR NOT NULL,
    description VARCHAR,
    status VARCHAR NOT NULL,
    priority VARCHAR,
    created_at TIMESTAMP,
    updated_at TIMESTAMP,
    closed_at TIMESTAMP,
    contact_email VARCHAR,
    source_system VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS subscriptions (
    subscription_id VARCHAR PRIMARY KEY,
    account_id VARCHAR NOT NULL,
    plan_tier VARCHAR NOT NULL,
    mrr_cents BIGINT NOT NULL,
    billing_entity_name VARCHAR,
    start_date DATE NOT NULL,
    renewal_date DATE,
    status VARCHAR NOT NULL,
    payment_terms VARCHAR,
    created_at TIMESTAMP
);

CREATE TABLE IF NOT EXISTS usage_events (
    event_id VARCHAR PRIMARY KEY,
    account_id VARCHAR NOT NULL,
    event_type VARCHAR NOT NULL,
    event_timestamp TIMESTAMP NOT NULL,
    payload JSON
);
