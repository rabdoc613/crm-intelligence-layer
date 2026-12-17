# Architectural Debt Register & Specification Variance Log

**Document ID:** SPEC-CHANGES-V1  
**Project:** CRM Intelligence Layer  
**Last Updated:** 2026-12-17  

---

## 1. Ratified Technical Debt Entries

### DEBT-001 (DEF-009 / D-07): Hop 1 Address Similarity Levenshtein Proxy
- **Original Spec Requirement:** Token-based Jaccard set similarity over parsed street address components (`RySD_CRMIntelligenceLayer_Spec_2026-12-03.md` §3.4).
- **Current Implementation:** Character-level Levenshtein edit distance ratio over normalized account names (`src/crm_intelligence/candidate_pipeline.py:167` passed as `addr_sim` into `compute_composite_score`).
- **Architectural Ruling (ADR-H4-006):** Retained as technical debt for Phase H1–H4 prototype. Recalibrating composite scoring weights and address tokenization is formally deferred to Phase H5 to prevent breaking locked candidate blocking baselines.

### DEBT-002 (DEF-010 / D-06): Hop 2 Vector Store Incremental Re-Embedding Invalidation
- **Original Spec Requirement:** Incremental synchronization and selective deletion/re-indexing of ticket and account chunks when parent records update.
- **Current Implementation:** `populate_vector_store()` re-chunks and inserts batches without diff-based pruning.
- **Architectural Ruling (ADR-H4-006):** Acceptable operational characteristic for <= 1,000 account prototypes. Differential vector invalidation and pruning is formally scheduled for Phase H5.

---

## 2. Invariant & Quality Gate Registry

| Invariant | Status | Governing Gate | Description |
|---|---|---|---|
| DEF-008 | CLOSED | Wave 4 | compute_evaluation_metrics guards missing predictions and returns None for empty bands. |
| DEF-009 | TRACKED | Wave 4 | Levenshtein account name proxy ratified as debt; calibration deferred to Phase H5. |
| DEF-010 | TRACKED | Wave 4 | Vector store incremental chunk pruning ratified as debt; deferred to Phase H5. |
