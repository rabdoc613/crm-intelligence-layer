# CRM Intelligence Layer — Architectural Decision Records & Specification Changes

**Document Version:** 1.2.0  
**Last Updated:** 2026-12-16  
**Governing Standard:** Studio Method Reference V1.2 / Python Coder V2.3  

---

## 1. Process ID Registry (P2-7)

| Process ID | Name | Definition & Governance Rule |
|---|---|---|
| **IFC-001** | Stage I/O Schema Immutability | Dataclass envelopes and database table definitions governing inter-hop communication are immutable once ratified. Output schemas must not add or remove fields without formal spec revision. |
| **IFC-003** | CLI Entry Point Contract | The CLI interface (`main.py`), argument flags (`--dry-run`, `--min-score`, etc.), and process exit codes (0: Success, 1: Recoverable / Validation error, 2: Fatal error) are locked and immutable. |
| **IFC-004** | Validator JSON Snapshot Fixture Contract | Evaluation golden sets and test fixtures must conform to structured schemas with $\ge 5$ records and standard envelope keys (`fixture_id`, `stage`, `synthetic`, `input`, `expected_output`). |
| **FP-014** | Configuration Namespace & Cascade Drift | Enforces zero tolerance for decentralized default values, model name aliases drifting between layers, or cascade ordering inversions. All settings must be anchored in `config.py` with Pydantic v2 `@model_validator(mode="after")`. |

---

## 2. Option A Remediation Audit Log (2026-12-16)

- **P1-2:** Preserved `config.BLOCKING_MIN_COMPOSITE_SCORE` ($0.65$) as default in `generate_candidate_pairs()`.
- **P1-3:** Canonicalized Ollama settings strictly on `OLLAMA_MODEL` and `OLLAMA_EMBED_MODEL`, removing dead aliases from `Settings`.
- **P1-4:** Promoted `DUCKDB_PATH` to Pydantic `Settings` field; validated 100% key parity with `.env.example`.
- **P2-5:** Codified `@model_validator(mode="after")` on `Settings` for invariant checks (`0.0 <= AUTO_REJECT_CEILING < AUTO_PASS_FLOOR <= 1.0`, blocking threshold consistency, feature weight sum = 1.0).
- **P2-6:** Applied 4-field Version Metadata Headers across all 9 submodules in `src/crm_intelligence/` and added `tests/unit/test_version_metadata.py`.
- **P2-7:** Authored `docs/SPEC_CHANGES.md` reconciling historical ADRs and Studio process contracts.

---

## 3. Historical Architectural Decision Records (ADRs)

### Change ID: ADR-H0-001 (Canonical Error Taxonomy)
- **Module:** `src/crm_intelligence/errors.py`
- **Rationale:** Establishes predictable exit codes (1=User/Config Error, 2=Fatal System Error) and eliminates broad string-based exception handling.

### Change ID: ADR-H0-002 (Immutable Tuple Boundaries)
- **Module:** `src/crm_intelligence/schemas.py`
- **Rationale:** Converts list fields in `PreflightReport` to immutable tuples to prevent silent post-instantiation mutation across pipeline hops (FP-014).

### Change ID: ADR-H0-003 (All-or-Nothing Multi-Table Ingestion)
- **Module:** `src/crm_intelligence/ingest.py`
- **Rationale:** Wraps ingestion across all CRM entities in a single DuckDB transaction, preventing orphaned account records if ticket/subscription files fail.

### Change ID: ADR-H0-004 (Schema Column Alignment)
- **Module:** `sql/schema.sql`
- **Rationale:** Adds `billing_entity_name` to subscriptions schema to maintain parity with synthetic CRM generator output.

### Change ID: ADR-H4-005 (Config Invariant Enforcement & Error Decoupling)
- **Ruling Reference:** SRR-CFG-001 / SRR-CFG-002 (SPEC-20261216-H4-REV1)
- **Modules:** `config.py`, `crm_error_core.py`, `src/crm_intelligence/errors.py`, `.env.example`
- **Rationale:**
  1. Enforces strict mathematical invariants in `config.py`: `AUTO_REJECT_CEILING < AUTO_PASS_FLOOR`, `BLOCKING_MIN_COMPOSITE_SCORE >= AUTO_REJECT_CEILING`, and feature weights sum to 1.0 (tolerance 1e-5).
  2. Resolves circular import deadlock by relocating `CrmIntelligenceError` and `ConfigurationError` to root leaf module `crm_error_core.py`.
  3. Establishes explicit `DUCKDB_PATH` setting and synchronizes all settings fields in `.env.example` backed by parity unit tests.
