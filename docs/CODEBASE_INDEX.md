# CODEBASE_INDEX.md — crm-intelligence-layer

> Source of truth for agent work. Upversioned to **Wave 1 Baseline** (commit `760fe9c`, 2026-12-17, SPEC-20261217-WAVE1-REV1).
> If the code and this index disagree, **the code wins**: regenerate this file and flag the difference.
> `⚠` = trap (look-alike name, duplicate, alias, or a code/doc contradiction). Items marked ⚠ that describe defects are **known issues, not patterns to copy**.

---

## 0. Import & Packaging Rules

- The package is imported as **`src.crm_intelligence.<module>`**, never as `crm_intelligence.<module>` (`pyproject.toml` sets `pythonpath = ["."]`).
- Settings come from the **top-level** `config.py` (`import config` or `from config import X`); it is not inside the package.
- `ConfigurationError` and `CrmIntelligenceError` are **defined** in the top-level `crm_error_core.py` and re-exported by `src.crm_intelligence.errors`. They are the same class objects, so catch either path.
- `src/crm_intelligence/__init__.py` eagerly imports all submodules except `ingest`, `blocking`, `scoring`, `candidate_pipeline`, `generators`, and `repository`. One broken import in any eagerly loaded module breaks `import src.crm_intelligence`.
- Canonical version metadata standard: `__version__`, `__last_modified__`, `__canonical__`, `__spec_version__`. Active spec values: `SPEC-20261217-WAVE1-REV1`, `SPEC-20261216-H4-REV1`, `SPEC-20261215-H3`.

---

## 1. Module & File Map

| Path | Responsibility | Public entry points |
|---|---|---|
| `config.py` | Pydantic `Settings` from env/`.env`, frozen; exposes module-level `Final` constants | `Settings`, `load_settings`, constants (§3.1) |
| `crm_error_core.py` | Root exception leaf, loads before config | `CrmIntelligenceError`, `ConfigurationError` |
| `src/crm_intelligence/errors.py` | Exception taxonomy with `exit_code` | §2.1 |
| `src/crm_intelligence/schemas.py` | Frozen dataclasses, Pydantic models, LLM JSON schema | §3.2 |
| `src/crm_intelligence/db.py` | [AMENDED] Facade delegating to `repository/` | `get_db_connection`, `init_schema`, `get_connection` (alias) |
| `src/crm_intelligence/repository/__init__.py` | [NEW W1] Public persistence exports | `get_db_connection`, `initialize_database_schema`, `save_candidate_pairs`, `fetch_candidate_pairs` |
| `src/crm_intelligence/repository/connection.py` | [NEW W1] DuckDB connection factory & read-only guard | `get_db_connection` |
| `src/crm_intelligence/repository/schema_manager.py` | [NEW W1] Topological idempotent DDL runner | `initialize_database_schema` |
| `src/crm_intelligence/repository/candidates.py` | [NEW W1] Candidate pairs batch upsert & score query | `save_candidate_pairs`, `fetch_candidate_pairs` |
| `src/crm_intelligence/ingest.py` | Atomic CSV → DuckDB load | `ingest_synthetic_estate`, `TABLE_FILES` |
| `src/crm_intelligence/generators/generate_crm_data.py` | [AMENDED W1] Deterministic synthetic CSV estate with `output_dir` | `generate_synthetic_data`, `SEED` |
| `src/crm_intelligence/blocking.py` | Hop 1 normalization and blocking keys | `normalize_company_name`, `normalize_domain`, `extract_phone_digits`, `generate_phonetic_key`, `build_blocking_index` |
| `src/crm_intelligence/scoring.py` | Hop 1 similarity and composite score | `calculate_string_similarities`, `compute_composite_score` |
| `src/crm_intelligence/candidate_pipeline.py` | [AMENDED W1] Hop 1 pair discovery and repository persistence | `generate_candidate_pairs` |
| `src/crm_intelligence/vector_store.py` | Hop 2 chunking, embedding, ChromaDB | `chunk_text_content`, `generate_embedding`, `initialize_vector_store`, `populate_vector_store`, `query_semantic_chunks` |
| `src/crm_intelligence/context_assembler.py` | Hop 2 SQL facts plus semantic chunks | `fetch_structured_context`, `assemble_hybrid_context` |
| `src/crm_intelligence/adjudicator.py` | Hop 2 prompt render, Ollama call, validation | `format_adjudication_prompt`, `validate_adjudication_response`, `adjudicate_candidate_pair` |
| `src/crm_intelligence/adjudication_pipeline.py` | Standalone Hop 2 batch runner | `execute_adjudication_pipeline` |
| `src/crm_intelligence/factuality_probe.py` | Gate 3b entity provenance probe | `verify_entity_provenance` |
| `src/crm_intelligence/policy_gate.py` | Gate 3c multi-rule policy evaluation | `evaluate_policy_rules` |
| `src/crm_intelligence/reversibility.py` | Gate 3d action reversibility check | `check_action_reversibility` |
| `src/crm_intelligence/audit_logger.py` | JSONL audit log and HITL queue appenders | `write_audit_log_entry`, `enqueue_hitl_ticket` |
| `src/crm_intelligence/governance_pipeline.py` | Hop 3 coordinator: gates → disposition → audit → DB commit | `execute_governance_pipeline` |
| `src/crm_intelligence/orchestrator.py` | End-to-end run with confidence cascade and dry-run safety | `classify_confidence_band`, `run_full_pipeline` |
| `src/crm_intelligence/evaluator.py` | Golden-set metrics and TCO/retrieval reports | `load_golden_set`, `compute_evaluation_metrics`, `generate_tco_report`, `generate_retrieval_report` |
| `main.py` | Production CLI → `run_full_pipeline` | `parse_args`, `main` |
| `eval/run_eval.py` | Benchmark CLI (SIMULATED, BFA-01) | `parse_args`, `main` |
| `verify_ollama.py` | Stage 0 preflight | `check_ollama_status`, `main` |
| `verify_blocking.py` | Hop 1 probe | `main` |
| `verify_adjudication.py` | Hop 2 probe | `parse_args`, `main` |
| `verify_governance.py` | Hop 3 probe | `parse_args`, `main` |
| `sql/schema.sql` | Base tables | `accounts`, `tickets`, `subscriptions`, `usage_events` |
| `sql/candidate_schema.sql` | Hop 1 table | `candidate_pairs` |
| `sql/adjudication_schema.sql` | Hop 2 table | `adjudication_decisions` |
| `sql/governance_schema.sql` | Hop 3 account columns plus audit table | `governance_audit_log` |
| `prompts/v1.0.0/` | Prompt template and manifest | `duplicate_adjudication.md`, `manifest.json` |
| `eval/golden_set_v1.jsonl` | 50 golden pairs | §3.6 |
| `audit/crm_intelligence_audit.jsonl` | Append-only audit log (runtime output) | — |
| `hitl/pending_queue.jsonl` | Append-only HITL queue (runtime output) | — |
| `data/synthetic/` | CSVs plus `crm_records.duckdb` (runtime data) | — |
| `data/chroma_db/` | Persistent Chroma store (runtime data) | — |

---

## 2. Key Functions & Classes

### 2.1 Errors (`src.crm_intelligence.errors`)

All errors inherit from `CrmIntelligenceError`. `exit_code: ClassVar[int]` is used by the CLIs.

| Class | Parent | `exit_code` |
|---|---|---|
| `CrmIntelligenceError` | `Exception` | 2 |
| `ConfigurationError` | `CrmIntelligenceError` | 1 |
| `InvalidInputError` | `CrmIntelligenceError` | 1 |
| `DatabaseError` | `CrmIntelligenceError` | 2 |
| `IngestionError` | `DatabaseError` | 2 |
| `ServiceUnavailableError` | `CrmIntelligenceError` | 2 |
| `MalformedResponseError` | `CrmIntelligenceError` | 2 |
| `VectorStoreError` | `CrmIntelligenceError` | 2 |
| `AdjudicationError` | `CrmIntelligenceError` | 2 |
| `GovernanceError` | `CrmIntelligenceError` | 2 |
| `FactualityError` | `GovernanceError` | **1** |
| `PolicyViolationError` | `GovernanceError` | **1** |
| `OrchestrationError` | `CrmIntelligenceError` | 2 |
| `EvaluationError` | `CrmIntelligenceError` | 2 |

⚠ `FactualityError` and `PolicyViolationError` are defined but returned as `(False, reason)` tuples in current gate modules.

### 2.2 Config (`config.py`)

- `class Settings(BaseModel)` — `model_config = ConfigDict(frozen=True, extra="ignore")`. Fields in §3.1.
- `load_settings(env_override: Mapping[str, str] | None = None) -> Settings` — validates env. Raises `ConfigurationError`.
- Module constants exported at top level (`DUCKDB_PATH`, `CHROMA_PERSIST_DIR`, `OLLAMA_MODEL`, etc.).

### 2.3 Persistence Repository Layer (`src.crm_intelligence.repository`)

- `connection.get_db_connection(db_path: pathlib.Path | str | None = None, read_only: bool = False) -> duckdb.DuckDBPyConnection`
  - Connects to `db_path` or `config.DUCKDB_PATH`. Supports `:memory:`.
  - When `read_only=True`, enforces DuckDB read-only mode and asserts file existence. Raises `DatabaseError` on missing file or open failure.
- `schema_manager.initialize_database_schema(conn: duckdb.DuckDBPyConnection, sql_dir: pathlib.Path | None = None) -> None`
  - Executes DDL files in strict topological order (`schema.sql` → `candidate_schema.sql` → `adjudication_schema.sql` → `governance_schema.sql`).
  - Idempotent. Raises `InvalidInputError` if `conn is None`, `DatabaseError` on missing file or SQL failure.
- `candidates.save_candidate_pairs(conn: duckdb.DuckDBPyConnection, pairs: list[CandidatePair], dry_run: bool = False) -> int`
  - Batch upserts pairs into `candidate_pairs`. If `dry_run=True` or `pairs` is empty, returns 0 with zero disk writes.
  - Transaction-managed (`BEGIN` / `COMMIT` / `ROLLBACK`). Raises `InvalidInputError` or `DatabaseError`.
- `candidates.fetch_candidate_pairs(conn: duckdb.DuckDBPyConnection, min_score: float = 0.0, max_score: float = 1.0) -> list[CandidatePair]`
  - Queries `candidate_pairs` filtering by `composite_score BETWEEN min_score AND max_score` ordered DESC.
  - Validates `0.0 <= min_score <= max_score <= 1.0`. Raises `InvalidInputError` or `DatabaseError`.
- `db.py` (Facade):
  - `get_db_connection` and `init_schema` delegate directly to `repository.connection` and `repository.schema_manager`.

### 2.4 Ingestion & Synthetic Generators

- `generators.generate_crm_data.generate_synthetic_data(num_accounts: int = 10, output_dir: pathlib.Path | None = None, seed: int = SEED) -> tuple[pathlib.Path, pathlib.Path, pathlib.Path]`
  - Generates deterministic CSVs (`accounts.csv`, `tickets.csv`, `subscriptions.csv`).
  - Writes to `output_dir` (default: `config.SYNTHETIC_DIR`). Returns 3-tuple of created paths.
  - Raises `InvalidInputError` if `num_accounts <= 0`, `IngestionError` on write failure.
- `ingest.ingest_synthetic_estate(conn: duckdb.DuckDBPyConnection | None = None, synthetic_dir: pathlib.Path | None = None) -> dict[str, int]`
  - Loads CSVs in transaction. Raises `FileNotFoundError` or `IngestionError`.

### 2.5 Hop 1 — Blocking, Scoring, Candidates

- `blocking.normalize_company_name(name: str | None) -> str`
- `blocking.normalize_domain(domain: str | None) -> str | None`
- `blocking.extract_phone_digits(phone: str | None) -> str | None`
- `blocking.generate_phonetic_key(normalized_name: str | None) -> str`
- `scoring.calculate_string_similarities(str_a: str | None, str_b: str | None) -> tuple[float, float]` — `(jaro_winkler, levenshtein)`.
- `scoring.compute_composite_score(name_sim: float, addr_sim: float, exact_domain: bool, exact_phone: bool, ...) -> float`
- `candidate_pipeline.generate_candidate_pairs(conn: duckdb.DuckDBPyConnection | None = None, min_score: float = config.BLOCKING_MIN_COMPOSITE_SCORE, max_score: float = 1.0, dry_run: bool = False) -> list[CandidatePair]`
  - Discovers pairs, calls `repository.schema_manager.initialize_database_schema`, and persists via `repository.candidates.save_candidate_pairs(conn, pairs, dry_run=dry_run)`.

### 2.6 Hop 2 — Vector Store, Context, Adjudication

- `vector_store.chunk_text_content(text: str | None, chunk_size: int = 512, overlap: int = 64) -> list[str]`
- `vector_store.generate_embedding(text: str, endpoint: str = EMBEDDINGS_ENDPOINT, model: str = OLLAMA_EMBEDDING_MODEL, timeout: int = REQUEST_TIMEOUT_SECONDS) -> list[float]`
- `vector_store.initialize_vector_store(persist_dir: pathlib.Path | None = None, collection_name: str | None = None) -> Any`
- `vector_store.populate_vector_store(duckdb_conn: duckdb.DuckDBPyConnection, collection: Any) -> int`
- `vector_store.query_semantic_chunks(collection: Any, query_text: str, account_ids: list[str] | tuple[str, ...], top_k: int = 6) -> list[TextChunk]`
- `context_assembler.fetch_structured_context(duckdb_conn: duckdb.DuckDBPyConnection, account_id: str) -> StructuredAccountContext`
  - ⚠ Currently does not project `accounts.country` (remediation scheduled in Wave 2 DEF-004).
- `context_assembler.assemble_hybrid_context(duckdb_conn: duckdb.DuckDBPyConnection, collection: Any, pair_id: str, source_id: str, target_id: str) -> HybridContextPayload`
- `adjudicator.format_adjudication_prompt(context: HybridContextPayload, prompt_template_path: pathlib.Path | None = None) -> tuple[str, str]`
- `adjudicator.validate_adjudication_response(raw_json: dict[str, Any], valid_account_ids: set[str]) -> dict[str, Any]`
- `adjudicator.adjudicate_candidate_pair(context: HybridContextPayload, endpoint: str = GENERATE_ENDPOINT, model: str = ADJUDICATION_MODEL_NAME, timeout: int = REQUEST_TIMEOUT_SECONDS) -> AdjudicationDecision`
  - ⚠ Replaces `referenced_entities` with valid IDs (remediation scheduled in Wave 2 DEF-003).

### 2.7 Hop 3 — Gates, Audit, Governance

- `factuality_probe.verify_entity_provenance(referenced_entities: Sequence[str], valid_account_ids: set[str]) -> tuple[bool, str | None]`
- `policy_gate.evaluate_policy_rules(source_ctx: StructuredAccountContext, target_ctx: StructuredAccountContext, decision: str, confidence: float, high_arr_threshold: float = 250000.0, confidence_floor: float = 0.7) -> tuple[bool, str | None]`
- `reversibility.check_action_reversibility(source_ticket_count: int, target_ticket_count: int, decision: str, max_tickets: int = 100) -> tuple[bool, str | None]`
- `audit_logger.write_audit_log_entry(entry: AuditLogEntry, log_path: pathlib.Path | None = None) -> None`
- `audit_logger.enqueue_hitl_ticket(item: HitlQueueItem, queue_path: pathlib.Path | None = None) -> None`
- `governance_pipeline.execute_governance_pipeline(duckdb_conn: duckdb.DuckDBPyConnection | None = None, dry_run: bool = False) -> list[AuditLogEntry]`

### 2.8 Hop 4 — Orchestration & Evaluation

- `orchestrator.classify_confidence_band(score: float, auto_pass_floor: float = config.AUTO_PASS_FLOOR, auto_reject_ceiling: float = config.AUTO_REJECT_CEILING) -> str`
- `orchestrator.run_full_pipeline(duckdb_conn: duckdb.DuckDBPyConnection | None = None, dry_run: bool = False, min_score: float = 0.0, max_score: float = 1.0) -> PipelineRunSummary`
  - Enforces read-only DB connection and skips disk writes when `dry_run=True`.
- `evaluator.load_golden_set(golden_set_path: pathlib.Path | None = None) -> list[dict]`
- `evaluator.compute_evaluation_metrics(results: Sequence[dict]) -> EvalMetricReport`
- `evaluator.generate_tco_report(report: EvalMetricReport, output_path: pathlib.Path | None = None) -> str`
- `evaluator.generate_retrieval_report(report: EvalMetricReport, output_path: pathlib.Path | None = None) -> str`

---

## 3. Data Schemas, Models & Config Keys

### 3.1 `Settings` fields = env var names (`config.py`)

| Key | Type | Default | Constraint |
|---|---|---|---|
| `OLLAMA_HOST` | `str` | `http://localhost:11434` | http(s) scheme |
| `OLLAMA_MODEL` | `str` | `llama3.2:3b` | min_length 1 |
| `OLLAMA_EMBED_MODEL` | `str` | `nomic-embed-text` | min_length 1 |
| `REQUEST_TIMEOUT_SECONDS` | `int` | 120 | (0, 3600] |
| `BLOCKING_MIN_COMPOSITE_SCORE` | `float` | 0.65 | [0, 1] |
| `JARO_WINKLER_WEIGHT` | `float` | 0.50 | [0, 1] |
| `LEVENSHTEIN_WEIGHT` | `float` | 0.30 | [0, 1] |
| `EXACT_DOMAIN_BONUS` | `float` | 0.20 | [0, 1] |
| `CHROMA_PERSIST_DIR` | `Path` | `<root>/data/chroma_db` | — |
| `CHROMA_COLLECTION_NAME` | `str` | `crm_unstructured_v1` | — |
| `ADJUDICATION_MODEL_NAME` | `str` | `llama3.2:3b` | — |
| `POLICY_HIGH_ARR_THRESHOLD_USD` | `float` | 250000.0 | ≥ 0 |
| `POLICY_CONFIDENCE_FLOOR` | `float` | 0.70 | [0, 1] |
| `REVERSIBILITY_MAX_TICKETS` | `int` | 100 | ≥ 0 |
| `AUTO_PASS_FLOOR` | `float` | 0.95 | [0, 1] |
| `AUTO_REJECT_CEILING` | `float` | 0.40 | [0, 1] |

### 3.2 Dataclasses (`src.crm_intelligence.schemas`)

All domain dataclasses are `@dataclass(frozen=True)` (IFC-001):
- `CandidatePair`: `pair_id`, `source_account_id`, `target_account_id`, `block_type`, `composite_score`, `name_similarity`, `address_similarity`, `exact_domain_match`, `exact_phone_match`, `rule_id`, `score_breakdown`.
- `AdjudicationDecision`: `decision_id`, `candidate_pair_id`, `source_account_id`, `target_account_id`, `decision`, `confidence`, `rationale`, `referenced_entities`, `dominant_signal`, `model_version`, `prompt_version`, `retrieval_latency_ms`, `inference_latency_ms`, `input_tokens`, `output_tokens`.
- `ValidationResult`: `schema_passed`, `factuality_passed`, `policy_passed`, `reversibility_passed`, `final_disposition`, `hitl_queue_reason`, `violation_details`.
- `AuditLogEntry`: `audit_log_id`, `timestamp`, `candidate_pair_id`, `source_account_id`, `target_account_id`, `final_disposition`, `action_type`, `decision`, `confidence`, `dominant_signal`, `hitl_queue_reason`, `schema_passed`, `factuality_passed`, `policy_passed`, `reversibility_passed`, `model_version`, `prompt_version`, `execution_latency_ms`.
- `PipelineRunSummary`: `total_candidates_discovered`, `auto_pass_bypassed`, `auto_reject_bypassed`, `ambiguous_adjudicated`, `total_committed`, `total_hitl_queued`, `total_rejected_validation`, `total_execution_ms`, `audit_entries_written`.

### 3.3 DuckDB Tables

- `accounts` (`sql/schema.sql` + `sql/governance_schema.sql`): `account_id` PK, `name`, `domain`, `industry`, `country`, `phone`, `billing_address`, `source_system`, `account_status`, `merged_into_account_id`, `merged_at`, `merged_audit_log_id`.
- `tickets` (`sql/schema.sql`): `ticket_id` PK, `account_id` FK, `subject`, `description`, `status`, `priority`, `contact_email`.
- `subscriptions` (`sql/schema.sql`): `subscription_id` PK, `account_id` FK, `plan_tier`, `mrr_cents`, `status`.
- `candidate_pairs` (`sql/candidate_schema.sql`): `pair_id` PK, `source_account_id` FK, `target_account_id` FK, `block_type`, `name_similarity`, `address_similarity`, `exact_domain_match`, `exact_phone_match`, `composite_score`, `created_at`.
- `adjudication_decisions` (`sql/adjudication_schema.sql`): `decision_id` PK, `candidate_pair_id` FK, `decision`, `confidence`, `rationale`, `referenced_entities`, `dominant_signal`, `model_version`, `prompt_version`, `created_at`.
- `governance_audit_log` (`sql/governance_schema.sql`): `audit_log_id` PK, `timestamp`, `candidate_pair_id` FK, `source_account_id` FK, `target_account_id` FK, `final_disposition`, `action_type`, `hitl_queue_reason`, `schema_passed`, `factuality_passed`, `policy_passed`, `reversibility_passed`, `execution_latency_ms`.

---

## 4. Canonical Constants & Process Vocabulary

- **Exit Codes (IFC-003):** `0` = SUCCESS · `1` = VALIDATION / USER ERROR · `2` = FATAL ERROR.
- **Decision Strings:** `MERGE`, `DISTINCT`, `NEEDS_HUMAN`.
- **Confidence Bands:** `AUTO_PASS`, `AUTO_REJECT`, `AMBIGUOUS`.
- **Dominant Signals:** `domain`, `name`, `address`, `ein`, `ticket_overlap`, `billing_entity`, `context_chunks`.
- **Test Baselines:** Wave 1 closed with **196 passing tests** across 26 test files with hermetic `tmp_path` disk isolation.
