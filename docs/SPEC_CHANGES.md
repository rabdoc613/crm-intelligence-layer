# CRM Intelligence Layer — Architectural Decision Records & Specification Changes

**Document Version:** 1.1.0  
**Last Updated:** 2026-12-16  
**Governing Standard:** Studio Method Reference V1.2 / Python Coder V2.3  

---

## 1. Process ID Registry (P2-7)

| Process ID | Name | Definition & Governance Rule |
|---|---|---|
| **IFC-001** | Stage I/O Schema Immutability | Dataclass envelopes and database table definitions governing inter-hop communication are immutable once ratified. Output schemas must not add or remove fields without formal spec revision. |
| **IFC-003** | CLI Entry Point Contract | The CLI interface (`main.py`), argument flags (`--dry-run`, `--min-score`, etc.), and process exit codes (0: Success, 1: Recoverable / Validation error, 2: Fatal error) are locked and immutable. |
| **IFC-004** | Validator JSON Snapshot Fixture Contract | Evaluation golden sets and test fixtures must conform to structured JSONL schemas with a minimum of 5 records and fixed ground-truth fields (`candidate_pair_id`, `decision`, `confidence`). |
| **FP-014** | Configuration Namespace & Cascade Drift | Enforces zero tolerance for decentralized default values, model name aliases drifting between layers, or cascade ordering inversions. All settings must be anchored in `config.py` with Pydantic v2 `@model_validator(mode="after")`. |

---

## 2. Option A Remediation Audit Log (2026-12-16)

- **P1-2:** Replaced hardcoded fallback in `generate_candidate_pairs` with `config.BLOCKING_MIN_COMPOSITE_SCORE`.
- **P1-3:** Canonicalized Ollama settings on `OLLAMA_MODEL` and `OLLAMA_EMBED_MODEL` while preserving backwards-compatible module constants.
- **P1-4:** Promoted `DUCKDB_PATH` to Pydantic `Settings` field; validated 100% key parity with `.env.example`.
- **P2-5:** Codified `@model_validator(mode="after")` on `Settings` for invariant checks (`0.0 <= AUTO_REJECT_CEILING < AUTO_PASS_FLOOR <= 1.0`, blocking threshold consistency, feature weight sum = 1.0).
- **P2-6:** Applied 4-field Version Metadata Headers across all 9 submodules in `src/crm_intelligence/` and added `tests/unit/test_version_metadata.py`.
- **P2-7:** Authored `docs/SPEC_CHANGES.md` documenting process governance contracts.

---

## 3. Historical Architectural Decision Records (ADRs)

### Change ID: ADR-H0-001 (Canonical Error Taxonomy)
- **Module:** `src/crm_intelligence/errors.py`
- **Rationale:** Establishes predictable exit codes (1=User/Config Error, 2=Fatal System Error) and eliminates broad string-based exception handling.
