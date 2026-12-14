# Architectural Decision Records & Specification Changes

## Change ID: ADR-H0-001 (Canonical Error Taxonomy)
- **Module:** `src/crm_intelligence/errors.py`
- **Rationale:** Establishes predictable exit codes (1=User/Config Error, 2=Fatal System Error) and eliminates broad string-based exception handling.

## Change ID: ADR-H0-002 (Immutable Tuple Boundaries)
- **Module:** `src/crm_intelligence/schemas.py`
- **Rationale:** Converts list fields in `PreflightReport` to immutable tuples to prevent silent post-instantiation mutation across pipeline hops (FP-014).

## Change ID: ADR-H0-003 (All-or-Nothing Multi-Table Ingestion)
- **Module:** `src/crm_intelligence/ingest.py`
- **Rationale:** Wraps ingestion across all CRM entities in a single DuckDB transaction, preventing orphaned account records if ticket/subscription files fail.

## Change ID: ADR-H0-004 (Schema Column Alignment)
- **Module:** `sql/schema.sql`
- **Rationale:** Adds `billing_entity_name` to subscriptions schema to maintain parity with synthetic CRM generator output.
