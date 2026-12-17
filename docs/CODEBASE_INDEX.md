# CODEBASE_INDEX.md — crm-intelligence-layer

> Source of truth for agent work. Generated from commit `b9610a3` (2026-12-16) by parsing the code with `ast`, plus `sql/*.sql` and data files. Nothing here is inferred.
> If the code and this index disagree, **the code wins**: regenerate this file and flag the difference.
> `⚠` = trap (look-alike name, duplicate, alias, or a code/doc contradiction). Items marked ⚠ that describe defects are **known issues, not patterns to copy**.

---

## 0. Import & Packaging Rules

- The package is imported as **`src.crm_intelligence.<module>`**, never as `crm_intelligence.<module>` (works only because `pyproject.toml` sets `pythonpath = ["."]`).
- Settings come from the **top-level** `config.py` (`import config` or `from config import X`); it is not inside the package.
- `ConfigurationError` and `CrmIntelligenceError` are **defined** in the top-level `crm_error_core.py` and re-exported by `src.crm_intelligence.errors`. They are the same class objects, so catch either path.
- `src/crm_intelligence/__init__.py` eagerly imports every submodule except `db`, `ingest`, `blocking`, `scoring`, `candidate_pipeline` and the generator. One broken import in any eagerly loaded module breaks `import src.crm_intelligence`.
- Every module is meant to carry a version block: `__version__`, `__last_modified__`, `__canonical__`, `__spec_version__`. Spec values currently in use: `SPEC-20261216-H4`, `SPEC-20261215-H3`, `SPEC-20261216-H4-REV1` (only `crm_error_core.py`).
  - ⚠ `blocking.py`, `scoring.py`, `adjudicator.py`, `vector_store.py`, `context_assembler.py`, `ingest.py`, `db.py`, `adjudication_pipeline.py` have **no** version block.

---

## 1. Module & File Map

| Path | Responsibility | Public entry points |
|---|---|---|
| `config.py` | Pydantic `Settings` from env/`.env`, frozen; exposes module-level `Final` constants | `Settings`, `load_settings`, constants (§3.1) |
| `crm_error_core.py` | Root exception leaf, loads before config | `CrmIntelligenceError`, `ConfigurationError` |
| `src/crm_intelligence/errors.py` | Exception taxonomy with `exit_code` | §2.1 |
| `src/crm_intelligence/schemas.py` | Frozen dataclasses, Pydantic models, LLM JSON schema | §3.2 |
| `src/crm_intelligence/db.py` | DuckDB connection, base DDL | `get_db_connection`, `init_schema`, `get_connection` (alias) |
| `src/crm_intelligence/ingest.py` | Atomic CSV → DuckDB load | `ingest_synthetic_estate`, `TABLE_FILES` |
| `src/crm_intelligence/generators/generate_crm_data.py` | Deterministic synthetic CSV estate | `generate_synthetic_data`, `SEED` |
| `src/crm_intelligence/blocking.py` | Hop 1 normalization and blocking keys | `normalize_company_name`, `normalize_domain`, `extract_phone_digits`, `generate_phonetic_key`, `build_blocking_index` |
| `src/crm_intelligence/scoring.py` | Hop 1 similarity and composite score | `calculate_string_similarities`, `compute_composite_score` |
| `src/crm_intelligence/candidate_pipeline.py` | Hop 1 pair discovery and persistence | `generate_candidate_pairs` |
| `src/crm_intelligence/vector_store.py` | Hop 2 chunking, embedding, ChromaDB | `chunk_text_content`, `generate_embedding`, `initialize_vector_store`, `populate_vector_store`, `query_semantic_chunks` |
| `src/crm_intelligence/context_assembler.py` | Hop 2 SQL facts plus semantic chunks | `fetch_structured_context`, `assemble_hybrid_context` |
| `src/crm_intelligence/adjudicator.py` | Hop 2 prompt render, Ollama call, validation | `format_adjudication_prompt`, `validate_adjudication_response`, `adjudicate_candidate_pair` |
| `src/crm_intelligence/adjudication_pipeline.py` | Standalone Hop 2 batch runner | `execute_adjudication_pipeline` |
| `src/crm_intelligence/factuality_probe.py` | Gate 3b | `verify_entity_provenance` |
| `src/crm_intelligence/policy_gate.py` | Gate 3c | `evaluate_policy_rules` |
| `src/crm_intelligence/reversibility.py` | Gate 3d | `check_action_reversibility` |
| `src/crm_intelligence/audit_logger.py` | JSONL audit log and HITL queue appenders | `write_audit_log_entry`, `enqueue_hitl_ticket` |
| `src/crm_intelligence/governance_pipeline.py` | Hop 3 coordinator: gates → disposition → audit → DB commit | `execute_governance_pipeline` |
| `src/crm_intelligence/orchestrator.py` | End-to-end run with confidence cascade | `classify_confidence_band`, `run_full_pipeline` |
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

⚠ `FactualityError` and `PolicyViolationError` are defined but **never raised**. Gate failures are returned as `(False, reason)` tuples instead.

### 2.2 Config (`config.py`)

- `class Settings(BaseModel)` — `model_config = ConfigDict(frozen=True, extra="ignore")`. Fields in §3.1.
- `load_settings(env_override: Mapping[str, str] | None = None) -> Settings` — validates env. Raises `ConfigurationError`; also raises it if `OLLAMA_HOST` is not `http://` or `https://`.
- Runs **at import time**: `_SETTINGS: Final[Settings] = load_settings()`. Module constants are copied from it.
- ⚠ Unknown env keys are silently ignored (`extra="ignore"`), so a misspelled key has no effect and raises no error.

### 2.3 Database & Ingestion

- `db.get_db_connection(db_path: pathlib.Path | str | None = None) -> duckdb.DuckDBPyConnection` — connects to `db_path` or `config.DUCKDB_PATH`. Raises `DatabaseError`.
- `db.get_connection` — ⚠ alias of `get_db_connection` (same object). Use `get_db_connection` in new code.
- `db.init_schema(conn: duckdb.DuckDBPyConnection, schema_path: pathlib.Path | None = None) -> None` — runs `SCHEMA_SQL_PATH`. Raises built-in `FileNotFoundError` if the file is missing, `DatabaseError` on SQL failure.
- `ingest.ingest_synthetic_estate(conn: duckdb.DuckDBPyConnection | None = None, synthetic_dir: pathlib.Path | None = None) -> dict[str, int]`
  - Loads `TABLE_FILES` inside one `BEGIN TRANSACTION`/`COMMIT`; on failure, `ROLLBACK` and raises `IngestionError`.
  - Raises built-in `FileNotFoundError` for a missing directory or CSV, and `InvalidInputError` for unknown or missing columns.
  - ⚠ `docs/boundary_contracts.md` claims all failures raise `IngestionError`. The missing-file paths raise `FileNotFoundError`.
- `generators.generate_crm_data.generate_synthetic_data(num_accounts: int = 10, seed: int = SEED) -> None` — **overwrites** `config.SYNTHETIC_DIR/{accounts,tickets,subscriptions}.csv`. Takes no output-path parameter.
  - ⚠ Function name is `generate_synthetic_data`, **not** `generate_crm_data` (that is the module name).

### 2.4 Hop 1 — Blocking, Scoring, Candidates

- `blocking.normalize_company_name(name: str | None) -> str` — strips legal suffixes (`_LEGAL_SUFFIXES_PATTERN`), punctuation and extra whitespace.
- `blocking.normalize_domain(domain: str | None) -> str | None` — strips the protocol, `www.` and the path.
- `blocking.extract_phone_digits(phone: str | None) -> str | None` — **last 7 digits**; extensions ignored.
- `blocking.generate_phonetic_key(normalized_name: str | None) -> str` — Metaphone of the first token. Sentinel `"UNKNOWN"` is skipped by blocking.
- `blocking.build_blocking_index(accounts: list[NormalizedAccount]) -> dict[str, set[str]]` — inverted index of key → account IDs.
  - ⚠ Not used by `candidate_pipeline`, which builds its own domain, phonetic and phone indexes inline.
- `scoring.calculate_string_similarities(str_a: str | None, str_b: str | None) -> tuple[float, float]` — returns `(jaro_winkler, levenshtein)`, each clamped to [0, 1].
- `scoring.compute_composite_score(name_sim: float, addr_sim: float, exact_domain: bool, exact_phone: bool, jw_weight: float = JARO_WINKLER_WEIGHT, lev_weight: float = LEVENSHTEIN_WEIGHT, domain_bonus: float = EXACT_DOMAIN_BONUS) -> float`
  - Formula: `name_sim*jw + addr_sim*lev`, plus `domain_bonus` if `exact_domain`, plus `domain_bonus*0.5` if `exact_phone` and not `exact_domain`; result clamped to [0, 1].
  - Raises `ValueError` if the weights sum to ≤ 0.
- `candidate_pipeline.generate_candidate_pairs(conn: duckdb.DuckDBPyConnection | None = None, min_score: float = config.BLOCKING_MIN_COMPOSITE_SCORE, max_score: float = 1.0) -> list[CandidatePair]`
  - Keeps pairs with `min_score <= composite <= max_score` (inclusive).
  - `pair_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{src_id}::{tgt_id}"))`, with `src_id < tgt_id` (lexicographic).
  - Side effects: DDL, then **`INSERT ... ON CONFLICT (pair_id) DO UPDATE` into `candidate_pairs`**, even when the orchestrator is in `dry_run`.
  - Raises `DatabaseError`, which wraps every failure.
  - ⚠ The `addr_sim` argument and the `address_similarity` column receive **name Levenshtein**. `billing_address` is fetched but not used.
  - ⚠ No filter on `account_status` / `merged_into_account_id`, so already-merged accounts are re-paired.

### 2.5 Hop 2 — Vector Store, Context, Adjudication

- `vector_store.chunk_text_content(text: str | None, chunk_size: int = 512, overlap: int = 64) -> list[str]` — character windows. Raises `ValueError` on bad sizes.
- `vector_store.generate_embedding(text: str, endpoint: str = EMBEDDINGS_ENDPOINT, model: str = OLLAMA_EMBEDDING_MODEL, timeout: int = REQUEST_TIMEOUT_SECONDS) -> list[float]` — retries.
  - Raises `VectorStoreError` (empty text, malformed response, API error) or `ServiceUnavailableError` (unreachable).
- `vector_store.initialize_vector_store(persist_dir: pathlib.Path | None = None, collection_name: str | None = None) -> Any` — Chroma `PersistentClient`, `get_or_create_collection`, `hnsw:space=cosine`. Raises `VectorStoreError`.
- `vector_store.populate_vector_store(duckdb_conn: duckdb.DuckDBPyConnection, collection: Any) -> int` — embeds `tickets.description` and `accounts.notes` (if that column exists). Returns the chunk count.
  - Chunk ID: `f"{prefix}_{source_id}_{idx}"` with prefix `ticket` or `note`. Metadata keys: `source_type` (`ticket_body` | `account_notes`), `source_id`, `account_id`, `chunk_index`.
  - Upserts in batches of `_UPSERT_BATCH_SIZE = 500`. **Never deletes**, so stale chunks persist. Raises `VectorStoreError`.
- `vector_store.query_semantic_chunks(collection: Any, query_text: str, account_ids: list[str] | tuple[str, ...], top_k: int = 6) -> list[TextChunk]` — filters on `account_id`.
  - Returns `[]` for empty input. Raises `ValueError` if `top_k <= 0`, `VectorStoreError` on a query failure.
- `context_assembler.fetch_structured_context(duckdb_conn: duckdb.DuckDBPyConnection, account_id: str) -> StructuredAccountContext`
  - Reads `accounts`, the ticket count, contact email domains, and active MRR (`sum(mrr_cents)/100`, `lower(status)='active'`).
  - Raises `InvalidInputError` (empty or unknown ID) or `DatabaseError`.
  - ⚠ Never selects `accounts.country`, so `billing_country` is always `None`.
- `context_assembler.assemble_hybrid_context(duckdb_conn: duckdb.DuckDBPyConnection, collection: Any, pair_id: str, source_id: str, target_id: str) -> HybridContextPayload` — SQL facts for both accounts plus `query_semantic_chunks(top_k=6)`.
- `adjudicator.format_adjudication_prompt(context: HybridContextPayload, prompt_template_path: pathlib.Path | None = None) -> tuple[str, str]` — returns `(system, user)`.
  - Default template: `PROMPT_DIR/"v1.0.0"/"duplicate_adjudication.md"`. Raises `ConfigurationError` if the template is missing or malformed.
- `adjudicator.validate_adjudication_response(raw_json: dict[str, Any], valid_account_ids: set[str]) -> dict[str, Any]` — `jsonschema` check against `DECISION_JSON_SCHEMA`. Raises `AdjudicationError`.
  - ⚠ Logs out-of-set IDs as "filtering" but does **not** filter them.
- `adjudicator.adjudicate_candidate_pair(context: HybridContextPayload, endpoint: str = GENERATE_ENDPOINT, model: str = ADJUDICATION_MODEL_NAME, timeout: int = REQUEST_TIMEOUT_SECONDS) -> AdjudicationDecision`
  - POSTs to Ollama (`format: "json"`, `stream: False`, 3 retries with backoff `2**attempt`). Raises `ServiceUnavailableError` (unreachable) or `AdjudicationError` (HTTP or other error).
  - On a parse or validation failure, returns the fallback `decision="NEEDS_HUMAN"`, `confidence=0.0`, `dominant_signal="context_chunks"`.
  - `decision_id = f"adj_{candidate_pair_id}_{int(time.time())}"`; `prompt_version="1.0.0"`; `model_version=<model arg>`.
  - ⚠ Replaces `referenced_entities` with valid IDs only (or both pair IDs), which makes Gate 3b unable to fail.
- `adjudication_pipeline.execute_adjudication_pipeline(duckdb_conn: duckdb.DuckDBPyConnection | None = None, min_composite_score: float = 0.4, max_composite_score: float = 0.95) -> list[AdjudicationDecision]`
  - Selects `candidate_pairs` with `composite_score > min AND < max` (**exclusive**), then assembles, adjudicates, and runs `INSERT OR REPLACE INTO adjudication_decisions`. Raises `DatabaseError`.
  - ⚠ Duplicates the orchestrator's Hop 2 loop and `_persist_decision` SQL. Used by `verify_adjudication.py`, **not** by `run_full_pipeline`.
  - ⚠ Its bounds `0.4` / `0.95` are literals, not `AUTO_REJECT_CEILING` / `AUTO_PASS_FLOOR`.

### 2.6 Hop 3 — Gates, Audit, Governance

- `factuality_probe.verify_entity_provenance(referenced_entities: Sequence[str], valid_account_ids: set[str]) -> tuple[bool, str | None]` — fails on empty refs, an empty valid set, or any ID outside the valid set.
- `policy_gate.evaluate_policy_rules(source_ctx: StructuredAccountContext, target_ctx: StructuredAccountContext, decision: str, confidence: float, high_arr_threshold: float = 250000.0, confidence_floor: float = 0.7) -> tuple[bool, str | None]`
  - Rules are evaluated in order; the **first failure wins**:
    1. `POLICY_HIGH_ARR` — either account's `active_mrr_usd*12` is above the threshold.
    2. `POLICY_CROSS_REGION` — both `billing_country` values are non-empty and they differ.
    3. `LLM_NEEDS_HUMAN` — `decision == "NEEDS_HUMAN"`.
    4. `LOW_CONFIDENCE` — `MERGE` with confidence below the floor.
  - ⚠ The literal defaults duplicate the config values. Callers pass `POLICY_HIGH_ARR_THRESHOLD_USD` and `POLICY_CONFIDENCE_FLOOR`.
  - ⚠ Rule 2 is currently unreachable (see `fetch_structured_context`).
- `reversibility.check_action_reversibility(source_ticket_count: int, target_ticket_count: int, decision: str, max_tickets: int = 100) -> tuple[bool, str | None]` — non-`MERGE` decisions pass. Returns `IRREVERSIBLE_ACTION` if either count is above `max_tickets`.
- `audit_logger.write_audit_log_entry(entry: AuditLogEntry, log_path: pathlib.Path | None = None) -> None` — appends JSON to `AUDIT_LOG_PATH`. Raises `GovernanceError`.
- `audit_logger.enqueue_hitl_ticket(item: HitlQueueItem, queue_path: pathlib.Path | None = None) -> None` — appends to `HITL_QUEUE_PATH`. Raises `GovernanceError`.
- `governance_pipeline.execute_governance_pipeline(duckdb_conn: duckdb.DuckDBPyConnection | None = None, dry_run: bool = False) -> list[AuditLogEntry]`
  - Processes `adjudication_decisions` rows that have no `governance_audit_log` row (joined on `candidate_pair_id`), ordered by `created_at`.
  - Gate order: 3a schema → 3b factuality → 3c policy → 3d reversibility. Disposition rules are in §4.3.
  - Non-dry-run steps, in this order: (1) JSONL audit append plus HITL enqueue, (2) `BEGIN`, (3) `INSERT governance_audit_log`, (4) soft-merge `UPDATE accounts`, (5) `COMMIT`. On failure: `ROLLBACK` and raise `DatabaseError`.
  - `audit_log_id = f"AUD-{uuid4().hex[:12].upper()}"`; HITL `queue_id = f"HITL-{uuid4().hex[:12].upper()}"`.
  - ⚠ The JSONL is written **before** the DB commit.
  - ⚠ Returns `[]` if the DB file is missing or the pending query fails, because a bare `except Exception` swallows the error.
  - ⚠ The schema DDL runs even when `dry_run=True`.
  - Soft merge: `SET account_status='merged', merged_into_account_id=<source_account_id>, merged_at=CURRENT_TIMESTAMP, merged_audit_log_id=<audit_id> WHERE account_id=<target_account_id>`. **The target is retired into the source.** Nothing checks for an already-merged account.
- Private helpers (don't call these from outside the module): `_parse_referenced_entities(raw: object) -> tuple[str, ...]`, `_ensure_governance_schema(conn) -> None`.

### 2.7 Hop 4 — Orchestration & Evaluation

- `orchestrator.classify_confidence_band(score: float, auto_pass_floor: float = config.AUTO_PASS_FLOOR, auto_reject_ceiling: float = config.AUTO_REJECT_CEILING) -> str`
  - Returns `"AUTO_PASS"` (`>= floor`), `"AUTO_REJECT"` (`<= ceiling`), or `"AMBIGUOUS"`.
  - Raises `InvalidInputError` if the score is outside [0, 1] or the bounds are not `0 <= ceiling < floor <= 1`.
- `orchestrator.run_full_pipeline(duckdb_conn: duckdb.DuckDBPyConnection | None = None, dry_run: bool = False, min_score: float = 0.0, max_score: float = 1.0) -> PipelineRunSummary`
  - Steps: Hop 1, then the cascade (bypass decisions or Hop 2), then `_persist_decision` (skipped on dry run), then `execute_governance_pipeline(dry_run=...)`.
  - The vector store is initialized lazily on the first `AMBIGUOUS` pair (skipped on dry run); init failure is logged and adjudication proceeds without chunks.
  - Re-raises `InvalidInputError`/`OrchestrationError`; wraps any other error in `OrchestrationError`.
  - ⚠ `min_score` defaults to `0.0`, not `BLOCKING_MIN_COMPOSITE_SCORE`. This is intentional, so the `AUTO_REJECT` band is reachable.
- Private: `_create_synthetic_bypass_decision(pair, band) -> AdjudicationDecision` and `_persist_decision(conn, decision) -> None`.
  - The bypass decision sets `decision_id="DEC-BYPASS-<12 hex upper>"`, `model_version=prompt_version="cascade-bypass-v1"` and `confidence=1.0`.
  - ⚠ `dominant_signal="ein"` when `exact_domain_match` is true, otherwise `"domain"`. EIN is never computed anywhere.
  - `_persist_decision` stores `referenced_entities` as `",".join(...)` with `INSERT OR REPLACE`.
- `evaluator.load_golden_set(golden_set_path: pathlib.Path | None = None) -> list[dict]` — reads JSONL. Raises `EvaluationError` if the file is missing, malformed or empty.
- `evaluator.compute_evaluation_metrics(results: Sequence[dict]) -> EvalMetricReport` — raises `InvalidInputError` if `results` is empty.
  - Expected per-row keys: `ground_truth_decision`, `predicted_decision`, `band`, `confidence`, `latency_ms`, `input_tokens`, `output_tokens`.
  - ⚠ A band with no rows reports precision/accuracy `1.0`, not N/A.
- `evaluator.generate_tco_report(report: EvalMetricReport, output_path: pathlib.Path | None = None) -> str` — writes `TCO_REPORT_PATH`. Raises `EvaluationError`.
- `evaluator.generate_retrieval_report(report: EvalMetricReport, output_path: pathlib.Path | None = None) -> str` — writes `RETRIEVAL_REPORT_PATH`.

### 2.8 Preflight

- `verify_ollama.check_ollama_status(tags_url: str = TAGS_ENDPOINT, generation_model: str = OLLAMA_GENERATION_MODEL, embedding_model: str = OLLAMA_EMBEDDING_MODEL, timeout: int = REQUEST_TIMEOUT_SECONDS) -> PreflightReport`
  - ⚠ Checks `OLLAMA_GENERATION_MODEL` (from env key `OLLAMA_MODEL`), **not** `ADJUDICATION_MODEL_NAME`, which is what the adjudicator actually uses.

---

## 3. Data Schemas, Models & Config Keys

### 3.1 `Settings` fields = env var names (`config.py`)

| Key | Type | Default | Constraint | Read by |
|---|---|---|---|---|
| `OLLAMA_HOST` | `str` | `http://localhost:11434` | http(s) scheme | derived endpoints |
| `OLLAMA_MODEL` | `str` | `llama3.2:3b` | min_length 1 | → `OLLAMA_GENERATION_MODEL` → `verify_ollama` |
| `OLLAMA_EMBED_MODEL` | `str` | `nomic-embed-text` | min_length 1 | → `OLLAMA_EMBEDDING_MODEL` → `verify_ollama`, `vector_store` |
| `REQUEST_TIMEOUT_SECONDS` | `int` | 120 | (0, 3600] | HTTP calls |
| `BLOCKING_MIN_COMPOSITE_SCORE` | `float` | 0.65 | [0, 1] | `generate_candidate_pairs` default |
| `JARO_WINKLER_WEIGHT` | `float` | 0.50 | [0, 1] | `compute_composite_score` |
| `LEVENSHTEIN_WEIGHT` | `float` | 0.30 | [0, 1] | `compute_composite_score` |
| `EXACT_DOMAIN_BONUS` | `float` | 0.20 | [0, 1] | `compute_composite_score`, breakdown |
| `CHROMA_PERSIST_DIR` | `Path` | `<root>/data/chroma_db` | — | `vector_store` |
| `CHROMA_COLLECTION_NAME` | `str` | `crm_unstructured_v1` | — | `vector_store` |
| `EMBEDDING_MODEL_NAME` | `str` | `nomic-embed-text` | — | ⚠ **not read anywhere** |
| `ADJUDICATION_MODEL_NAME` | `str` | `llama3.2:3b` | — | `adjudicator` |
| `ADJUDICATION_TEMPERATURE` | `float` | 0.1 | [0, 1] | `adjudicator` |
| `ADJUDICATION_TOP_P` | `float` | 0.9 | [0, 1] | `adjudicator` |
| `ADJUDICATION_MAX_TOKENS` | `int` | 400 | [50, 2048] | `adjudicator` (`num_predict`) |
| `ADJUDICATION_SEED` | `int` | 42 | — | `adjudicator` |
| `POLICY_HIGH_ARR_THRESHOLD_USD` | `float` | 250000.0 | ≥ 0 | governance → policy gate |
| `POLICY_CONFIDENCE_FLOOR` | `float` | 0.70 | [0, 1] | governance → policy gate (**LLM confidence scale**) |
| `REVERSIBILITY_MAX_TICKETS` | `int` | 100 | ≥ 0 | governance → reversibility |
| `AUDIT_DIR` | `Path` | `<root>/audit` | — | `AUDIT_LOG_PATH` |
| `HITL_DIR` | `Path` | `<root>/hitl` | — | `HITL_QUEUE_PATH` |
| `AUTO_PASS_FLOOR` | `float` | 0.95 | [0, 1] | cascade (**deterministic score scale**) |
| `AUTO_REJECT_CEILING` | `float` | 0.40 | [0, 1] | cascade (**deterministic score scale**) |
| `EVAL_DIR` | `Path` | `<root>/eval` | — | eval paths |
| `GPT4O_INPUT_COST_PER_M` / `GPT4O_OUTPUT_COST_PER_M` | `float` | 2.50 / 10.00 | ≥ 0 | evaluator TCO |
| `CLAUDE_SONNET_INPUT_COST_PER_M` / `CLAUDE_SONNET_OUTPUT_COST_PER_M` | `float` | 3.00 / 15.00 | ≥ 0 | evaluator TCO |
| `CLAUDE_HAIKU_INPUT_COST_PER_M` / `CLAUDE_HAIKU_OUTPUT_COST_PER_M` | `float` | 0.80 / 4.00 | ≥ 0 | evaluator TCO |
| `LOCAL_POWER_DRAW_WATTS` | `float` | 45.0 | ≥ 0 | evaluator TCO |
| `LOCAL_ELECTRICITY_COST_KWH` | `float` | 0.15 | ≥ 0 | evaluator TCO |

**Derived constants (not overridable from env):**

| Constant | Value |
|---|---|
| `PROJECT_ROOT` | directory containing `config.py` |
| `OLLAMA_BASE_URL` | `OLLAMA_HOST` with trailing `/` stripped |
| `TAGS_ENDPOINT` | `<base>/api/tags` |
| `GENERATE_ENDPOINT` | `<base>/api/generate` |
| `EMBEDDINGS_ENDPOINT` | `<base>/api/embeddings` |
| `OLLAMA_GENERATION_MODEL` | copy of `OLLAMA_MODEL` |
| `OLLAMA_EMBEDDING_MODEL` | copy of `OLLAMA_EMBED_MODEL` |
| `AUDIT_LOG_PATH` | `AUDIT_DIR/crm_intelligence_audit.jsonl` |
| `HITL_QUEUE_PATH` | `HITL_DIR/pending_queue.jsonl` |
| `GOLDEN_SET_PATH` | `EVAL_DIR/golden_set_v1.jsonl` |
| `TCO_REPORT_PATH` | `EVAL_DIR/tco_comparison_v1.md` |
| `RETRIEVAL_REPORT_PATH` | `EVAL_DIR/retrieval_comparison_v1.md` |
| `DATA_DIR` | `<root>/data` |
| `SYNTHETIC_DIR` | `DATA_DIR/synthetic` |
| `SQL_DIR` | `<root>/sql` |
| `PROMPT_DIR` | `<root>/prompts` |
| `SCHEMA_SQL_PATH` | `SQL_DIR/schema.sql` |
| `CANDIDATE_SQL_PATH` | `SQL_DIR/candidate_schema.sql` |
| `ADJUDICATION_SQL_PATH` | `SQL_DIR/adjudication_schema.sql` |
| `GOVERNANCE_SQL_PATH` | `SQL_DIR/governance_schema.sql` |
| `DUCKDB_PATH` | `SYNTHETIC_DIR/crm_records.duckdb` |

**`.env.example` keys** (⚠ mismatches with `Settings`):

| Key in `.env.example` | Status |
|---|---|
| `OLLAMA_HOST`, `OLLAMA_MODEL`, `OLLAMA_EMBED_MODEL` | valid `Settings` fields |
| `CHROMA_PERSIST_DIRECTORY` | ⚠ ignored — the field is `CHROMA_PERSIST_DIR` |
| `DUCKDB_PATH` | ⚠ ignored — derived constant, not a field |
| `LOG_LEVEL` | ⚠ ignored — not a field, not read anywhere |

### 3.2 Dataclasses & Pydantic Models (`src.crm_intelligence.schemas`)

All are **frozen**. Fields listed without a default are required.

**`OllamaModelInfo(BaseModel)`** — `name: str` (min_length 1)

**`OllamaTagsResponse(BaseModel)`** — `models: list[OllamaModelInfo] = []`

**`PreflightReport`**

| Field | Type | Default |
|---|---|---|
| `server_running` | `bool` | required |
| `generation_model_available` | `bool` | required |
| `embedding_model_available` | `bool` | required |
| `missing_models` | `tuple[str, ...]` | required |
| `discovered_models` | `tuple[str, ...]` | required |
| `status_message` | `str` | required |
| `execution_latency_ms` | `int` | `0` |

**`NormalizedAccount`**

| Field | Type | Default |
|---|---|---|
| `account_id` | `str` | required |
| `raw_name` | `str` | required |
| `normalized_name` | `str` | required |
| `clean_domain` | `str \| None` | `None` |
| `phonetic_key` | `str \| None` | `None` |
| `phone_digits` | `str \| None` | `None` |
| `address_tokens` | `str \| None` | `None` |
| `source_system` | `str \| None` | `None` |
| `ein_cleaned` | `str \| None` | `None` |
| `raw_address` | `str \| None` | `None` |
| `primary_metaphone` | `str \| None` | `None` |
| `secondary_metaphone` | `str \| None` | `None` |
| `first_token_metaphone` | `str \| None` | `None` |
| `first_token_normalized` | `str \| None` | `None` |

- ⚠ Alias properties: `original_name` → `raw_name`; `cleaned_domain` → `clean_domain`. Use the field names, not the aliases.
- ⚠ `candidate_pipeline` sets `address_tokens=None` and `primary_metaphone=phonetic_key`. `ein_cleaned`, `raw_address`, `secondary_metaphone`, `first_token_*` are never populated.

**`CandidateScoreBreakdown`**

| Field | Type | Default |
|---|---|---|
| `domain_exact` | `bool` | `False` |
| `domain_score` | `float` | `0.0` |
| `name_jaro_winkler` | `float` | `0.0` |
| `name_levenshtein` | `float` | `0.0` |
| `composite_score` | `float` | `0.0` |

**`CandidatePair`**

| Field | Type | Default |
|---|---|---|
| `pair_id` | `str` | required |
| `source_account_id` | `str` | required |
| `target_account_id` | `str` | required |
| `block_type` | `str` | `'phonetic_domain'` |
| `composite_score` | `float` | `0.0` |
| `name_similarity` | `float` | `0.0` |
| `address_similarity` | `float` | `0.0` |
| `exact_domain_match` | `bool` | `False` |
| `exact_phone_match` | `bool` | `False` |
| `rule_id` | `str` | `''` |
| `score_breakdown` | `CandidateScoreBreakdown \| None` | `None` |

- `block_type` as produced by `generate_candidate_pairs`: comma-joined, sorted subset of `domain`, `phone`, `phonetic` (e.g. `"domain,phonetic"`). The default `'phonetic_domain'` is never produced by the pipeline.
- ⚠ `rule_id` and `score_breakdown` are not persisted to `candidate_pairs`.

**`TextChunk`** — all required: `chunk_id: str`, `source_type: str`, `source_id: str`, `account_id: str`, `chunk_index: int`, `text_content: str`

**`StructuredAccountContext`**

| Field | Type | Default |
|---|---|---|
| `account_id` | `str` | required |
| `name` | `str` | required |
| `domain` | `str \| None` | required |
| `phone` | `str \| None` | required |
| `billing_address` | `str \| None` | required |
| `industry` | `str \| None` | required |
| `source_system` | `str` | required |
| `ticket_count` | `int` | required |
| `contact_email_domains` | `tuple[str, ...]` | `()` |
| `active_mrr_usd` | `float` | `0.0` |
| `billing_country` | `str \| None` | `None` |

- ⚠ `billing_country` (dataclass field) maps to SQL column `accounts.country`. Neither a `billing_country` column nor a `country` field exists.

**`HybridContextPayload`**

| Field | Type | Default |
|---|---|---|
| `candidate_pair_id` | `str` | required |
| `source_account` | `StructuredAccountContext` | required |
| `target_account` | `StructuredAccountContext` | required |
| `retrieved_chunks` | `tuple[TextChunk, ...]` | `()` |
| `retrieval_latency_ms` | `int` | `0` |

- ⚠ Here the key is `candidate_pair_id`; in `CandidatePair` it is `pair_id`. Same value, different names.

**`AdjudicationDecision`** — all required:
`decision_id: str`, `candidate_pair_id: str`, `source_account_id: str`, `target_account_id: str`, `decision: str`, `confidence: float`, `rationale: str`, `referenced_entities: tuple[str, ...]`, `dominant_signal: str`, `model_version: str`, `prompt_version: str`, `retrieval_latency_ms: int`, `inference_latency_ms: int`, `input_tokens: int`, `output_tokens: int`

**`ValidationResult`**

| Field | Type | Default |
|---|---|---|
| `schema_passed` | `bool` | required |
| `factuality_passed` | `bool` | required |
| `policy_passed` | `bool` | required |
| `reversibility_passed` | `bool` | required |
| `final_disposition` | `str` | required |
| `hitl_queue_reason` | `str \| None` | `None` |
| `violation_details` | `str \| None` | `None` |

- ⚠ Imported by `governance_pipeline` but **never constructed** anywhere.

**`AuditLogEntry`** — serialized one-per-line to `AUDIT_LOG_PATH`

| Field | Type | Default |
|---|---|---|
| `audit_log_id` | `str` | required |
| `timestamp` | `str` (ISO-8601 UTC) | required |
| `candidate_pair_id` | `str` | required |
| `source_account_id` | `str` | required |
| `target_account_id` | `str` | required |
| `final_disposition` | `str` | required |
| `action_type` | `str` | required |
| `decision` | `str` | required |
| `confidence` | `float` | required |
| `dominant_signal` | `str` | required |
| `hitl_queue_reason` | `str \| None` | required (no default) |
| `schema_passed` | `bool` | required |
| `factuality_passed` | `bool` | required |
| `policy_passed` | `bool` | required |
| `reversibility_passed` | `bool` | required |
| `model_version` | `str` | required |
| `prompt_version` | `str` | required |
| `execution_latency_ms` | `int` | `0` |

- ⚠ The JSONL record has 18 fields; the `governance_audit_log` table has 13 (no `decision`, `confidence`, `dominant_signal`, `model_version`, `prompt_version`). Its DB `timestamp` is `CURRENT_TIMESTAMP`, not the JSONL value.

**`HitlQueueItem`** — all required, serialized to `HITL_QUEUE_PATH`:
`queue_id: str`, `candidate_pair_id: str`, `queued_at: str`, `queue_reason: str`, `source_account_id: str`, `target_account_id: str`, `recommended_decision: str`, `confidence: float`, `rationale: str`

- ⚠ `queue_reason` (HITL item) = `hitl_queue_reason` (audit entry). Different names, same value.

**`PipelineRunSummary`** — all `int`, required:
`total_candidates_discovered`, `auto_pass_bypassed`, `auto_reject_bypassed`, `ambiguous_adjudicated`, `total_committed`, `total_hitl_queued`, `total_rejected_validation`, `total_execution_ms`, `audit_entries_written`

- ⚠ `total_committed` counts `final_disposition == "COMMITTED"`, which includes `DISTINCT` actions, not only merges (despite `main.py` printing "Total Committed Merges").

**`EvalMetricReport`** — all `float` except the first, required:
`total_pairs_evaluated: int`, `overall_accuracy`, `ambiguous_band_accuracy`, `auto_pass_precision`, `auto_reject_precision`, `brier_calibration_score`, `mean_inference_latency_ms`, `local_tco_per_100k_usd`, `gpt4o_tco_per_100k_usd`, `claude_sonnet_tco_per_100k_usd`, `claude_haiku_tco_per_100k_usd`

### 3.3 LLM Output Contract — `DECISION_JSON_SCHEMA` (IFC-001)

Draft-07, `additionalProperties: false`. All five keys are required.

| Key | Type | Allowed values / bounds |
|---|---|---|
| `decision` | string | `MERGE` \| `DISTINCT` \| `NEEDS_HUMAN` |
| `confidence` | number | `0.0` – `1.0` |
| `rationale` | string | maxLength 500 |
| `referenced_entities` | array of string | — |
| `dominant_signal` | string | `domain` \| `name` \| `address` \| `ein` \| `ticket_overlap` \| `billing_entity` \| `context_chunks` |

### 3.4 DuckDB Tables

DDL runs per hop: `db.init_schema` (base), `candidate_pipeline._ensure_candidate_schema`, `adjudication_pipeline` (inline), `governance_pipeline._ensure_governance_schema`. ⚠ The orchestrator never runs `adjudication_schema.sql`; `adjudication_decisions` must already exist.

**`accounts`** (`sql/schema.sql`, extended by `sql/governance_schema.sql`)

| Column | Type | Notes |
|---|---|---|
| `account_id` | VARCHAR | PRIMARY KEY |
| `name` | VARCHAR | NOT NULL |
| `domain` | VARCHAR | |
| `normalized_domain` | VARCHAR | ⚠ populated by generator; pipeline recomputes via `normalize_domain` instead |
| `industry` | VARCHAR | |
| `country` | VARCHAR | ⚠ never read by pipeline code |
| `phone` | VARCHAR | |
| `billing_address` | VARCHAR | |
| `created_at` | TIMESTAMP | |
| `is_active` | BOOLEAN | DEFAULT TRUE |
| `source_system` | VARCHAR | NOT NULL |
| `external_id` | VARCHAR | |
| `metadata` | JSON | |
| `account_status` | VARCHAR | added by H3; DEFAULT `'active'`; value written: `'merged'` |
| `merged_into_account_id` | VARCHAR | added by H3 |
| `merged_at` | TIMESTAMP | added by H3 |
| `merged_audit_log_id` | VARCHAR | added by H3 |

- ⚠ `is_active` (H0 boolean) and `account_status` (H3 string) both describe lifecycle; only `account_status` is written by governance.
- A `notes` column does not exist; `populate_vector_store` checks for it and indexes it only if present.

**`tickets`**: `ticket_id` VARCHAR PK, `account_id` VARCHAR, `subject` VARCHAR NOT NULL, `description` VARCHAR, `status` VARCHAR NOT NULL, `priority` VARCHAR, `created_at` TIMESTAMP, `updated_at` TIMESTAMP, `closed_at` TIMESTAMP, `contact_email` VARCHAR, `source_system` VARCHAR NOT NULL

**`subscriptions`**: `subscription_id` VARCHAR PK, `account_id` VARCHAR NOT NULL, `plan_tier` VARCHAR NOT NULL, `mrr_cents` BIGINT NOT NULL, `billing_entity_name` VARCHAR, `start_date` DATE NOT NULL, `renewal_date` DATE, `status` VARCHAR NOT NULL, `payment_terms` VARCHAR, `created_at` TIMESTAMP

- ⚠ Money is stored as `mrr_cents` (integer cents); context converts to `active_mrr_usd` (dollars, monthly); policy multiplies by 12 for ARR.

**`usage_events`**: `event_id` VARCHAR PK, `account_id` VARCHAR NOT NULL, `event_type` VARCHAR NOT NULL, `event_timestamp` TIMESTAMP NOT NULL, `payload` JSON. ⚠ Not in `TABLE_FILES`; never ingested or read.

**`candidate_pairs`** (`sql/candidate_schema.sql`)

| Column | Type | Notes |
|---|---|---|
| `pair_id` | VARCHAR | PRIMARY KEY |
| `source_account_id` | VARCHAR | NOT NULL, FK → `accounts` |
| `target_account_id` | VARCHAR | NOT NULL, FK → `accounts` |
| `block_type` | VARCHAR | NOT NULL |
| `name_similarity` | DOUBLE | NOT NULL (Jaro-Winkler on names) |
| `address_similarity` | DOUBLE | NOT NULL (⚠ actually name Levenshtein) |
| `exact_domain_match` | BOOLEAN | NOT NULL |
| `exact_phone_match` | BOOLEAN | NOT NULL |
| `composite_score` | DOUBLE | NOT NULL |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP |

- ⚠ The inline fallback DDL in `candidate_pipeline.py` omits the two foreign keys.

**`adjudication_decisions`** (`sql/adjudication_schema.sql`)

| Column | Type | Notes |
|---|---|---|
| `decision_id` | VARCHAR | PRIMARY KEY |
| `candidate_pair_id` | VARCHAR | NOT NULL, FK → `candidate_pairs(pair_id)` |
| `source_account_id` | VARCHAR | NOT NULL, FK → `accounts` |
| `target_account_id` | VARCHAR | NOT NULL, FK → `accounts` |
| `decision` | VARCHAR | NOT NULL — `MERGE` \| `DISTINCT` \| `NEEDS_HUMAN` |
| `confidence` | DOUBLE | NOT NULL, [0, 1] |
| `rationale` | VARCHAR | NOT NULL, ≤ 500 chars |
| `referenced_entities` | VARCHAR | NOT NULL — **comma-separated** IDs (tuple in Python) |
| `dominant_signal` | VARCHAR | NOT NULL — enum in §3.3 |
| `model_version` | VARCHAR | NOT NULL |
| `prompt_version` | VARCHAR | NOT NULL |
| `retrieval_latency_ms` | INTEGER | NOT NULL |
| `inference_latency_ms` | INTEGER | NOT NULL |
| `input_tokens` | INTEGER | NOT NULL |
| `output_tokens` | INTEGER | NOT NULL |
| `created_at` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP |

**`governance_audit_log`** (`sql/governance_schema.sql`)

| Column | Type | Notes |
|---|---|---|
| `audit_log_id` | VARCHAR | PRIMARY KEY |
| `timestamp` | TIMESTAMP | DEFAULT CURRENT_TIMESTAMP |
| `candidate_pair_id` | VARCHAR | NOT NULL, FK → `candidate_pairs(pair_id)` |
| `source_account_id` | VARCHAR | NOT NULL, FK → `accounts` |
| `target_account_id` | VARCHAR | NOT NULL, FK → `accounts` |
| `final_disposition` | VARCHAR | NOT NULL — §4.3 |
| `action_type` | VARCHAR | NOT NULL — §4.3 |
| `hitl_queue_reason` | VARCHAR | §4.3 |
| `schema_passed` | BOOLEAN | NOT NULL |
| `factuality_passed` | BOOLEAN | NOT NULL |
| `policy_passed` | BOOLEAN | NOT NULL |
| `reversibility_passed` | BOOLEAN | NOT NULL |
| `execution_latency_ms` | INTEGER | NOT NULL |

- ⚠ The inline fallback DDL in `governance_pipeline.py` omits the three foreign keys.

### 3.5 CLI Flags & Exit Codes

**`main.py`**

| Flag | Type | Default |
|---|---|---|
| `--dry-run` | flag | `False` |
| `--verbose`, `-v` | flag | `False` |
| `--db-path` | `pathlib.Path` | `config.DUCKDB_PATH` |
| `--min-score` | `float` | `0.0` |
| `--max-score` | `float` | `1.0` |

Exit: `0` success · `1` zero candidates discovered · `err.exit_code` for `CrmIntelligenceError` · `2` any other exception.

**`eval/run_eval.py`**: `--golden-set` (default `config.GOLDEN_SET_PATH`), `--verbose`. Exit: `0` success · `1` accuracy < 80% · `err.exit_code` · `2` other.

**`verify_adjudication.py`**: `--min-score` (default `0.40`), `--max-score` (default `0.95`). Exit: `0` / `1` / `2`.

**`verify_governance.py`**: `--dry-run`, `--verbose`. Exit: `0` / `1` / `2`.

**`verify_blocking.py`**, **`verify_ollama.py`**: no flags. Exit: `0` / `1` / `2`.

**Exit code taxonomy (IFC-003):** `0` = success · `1` = user/config error or warning · `2` = fatal system error.

### 3.6 Golden Set Rows (`eval/golden_set_v1.jsonl`)

50 rows (10 `AUTO_PASS`, 10 `AUTO_REJECT`, 30 `AMBIGUOUS` by `composite_score`). Keys observed in every row:

| Key | Type | Values observed |
|---|---|---|
| `pair_id` | str | `GOLDEN-001` … |
| `source_account_id` | str | `ACC-G001` … |
| `target_account_id` | str | `ACC-G002` … |
| `composite_score` | float | [0, 1] |
| `ground_truth_decision` | str | `MERGE` \| `DISTINCT` |
| `band` | str | `AUTO_PASS` \| `AUTO_REJECT` \| `AMBIGUOUS` (informational; `run_eval` recomputes the band) |
| `simulated_pred_decision` | str | `MERGE` \| `DISTINCT` |
| `simulated_confidence` | float | — |
| `simulated_input_tokens` | int | — |
| `simulated_output_tokens` | int | — |

- ⚠ `run_eval.py` falls back to `ground_truth_decision` when `simulated_pred_decision` is missing (scored as correct). All 30 current ambiguous rows have the field.

### 3.7 Prompt Manifest (`prompts/v1.0.0/manifest.json`)

`prompt_id: "duplicate_adjudication"`, `version: "1.0.0"`, `created_date: "2026-12-14"`, `author: "Python Strategist | bot.RySD"`, `target_model: "llama3.2:3b"`, `temperature: 0.1`, `top_p: 0.9`, `seed: 42`, `format: "json"`

- ⚠ The adjudicator hard-codes the template path `v1.0.0/...` and `prompt_version="1.0.0"`; it does not read the manifest. Changing the prompt version means editing both.

---

## 4. Canonical Constants & Naming Rules

### 4.1 Decision & Band Strings

| Domain | Allowed values |
|---|---|
| `decision` | `MERGE`, `DISTINCT`, `NEEDS_HUMAN` |
| confidence band | `AUTO_PASS`, `AUTO_REJECT`, `AMBIGUOUS` |
| `dominant_signal` | `domain`, `name`, `address`, `ein`, `ticket_overlap`, `billing_entity`, `context_chunks` |
| `source_type` (chunks) | `ticket_body`, `account_notes` |
| `block_type` tokens | `domain`, `phonetic`, `phone` (comma-joined, sorted) |
| `account_status` | `active` (default), `merged` |

### 4.2 Version & ID Formats

| Item | Format |
|---|---|
| Candidate `pair_id` | UUIDv5 of `"{src_id}::{tgt_id}"` under `NAMESPACE_DNS` |
| LLM `decision_id` | `adj_{candidate_pair_id}_{unix_seconds}` |
| Bypass `decision_id` | `DEC-BYPASS-{12 hex, upper}` |
| `audit_log_id` | `AUD-{12 hex, upper}` |
| HITL `queue_id` | `HITL-{12 hex, upper}` |
| LLM `prompt_version` | `1.0.0` |
| Bypass `model_version` / `prompt_version` | `cascade-bypass-v1` |
| Synthetic account IDs | `ACC-0001` … (generator); `ACC-G001` … (golden set) |

### 4.3 Governance Disposition Rules

Precedence (first match wins) in `execute_governance_pipeline`:

| Condition | `final_disposition` | `hitl_queue_reason` | `action_type` |
|---|---|---|---|
| Gate 3a schema fails | `REJECTED_VALIDATION` | `SCHEMA_VIOLATION` | `NO_OP` |
| Gate 3b factuality fails | `REJECTED_VALIDATION` | `FACTUALITY_FAIL` | `NO_OP` |
| Gate 3c policy fails | `HITL_QUEUED` | `POLICY_HIGH_ARR` \| `POLICY_CROSS_REGION` \| `LLM_NEEDS_HUMAN` \| `LOW_CONFIDENCE` | `NO_OP` |
| Gate 3d reversibility fails | `HITL_QUEUED` | `IRREVERSIBLE_ACTION` | `NO_OP` |
| All pass, `decision == MERGE` | `COMMITTED` | `None` | `MERGE` |
| All pass, `decision == DISTINCT` | `COMMITTED` | `None` | `DISTINCT` |

- Both `REJECTED_VALIDATION` and `HITL_QUEUED` dispositions enqueue a HITL ticket. Only `COMMITTED` + `MERGE` updates `accounts`.

### 4.4 Process IDs Referenced in Code

| ID | Where used | Definition in repo |
|---|---|---|
| `IFC-001` | `schemas.py` section headers (LLM JSON contract and schemas) | ⚠ none |
| `IFC-003` | `main.py`, `eval/run_eval.py`, `verify_governance.py`, CLI unit tests (exit-code taxonomy) | ⚠ none |
| `IFC-004` | `tests/test_governance_pipeline.py` (fixture parity, ≥ 5 records) | ⚠ none |
| `FP-014` | `tests/unit/test_preflight.py`, `docs/SPEC_CHANGES.md` (immutability) | ⚠ none |
| `ADR-H0-001` … `ADR-H0-004` | `docs/SPEC_CHANGES.md` | defined there |
| `SRR-CFG-002`, `ADR-H4-005` | `crm_error_core.py` docstring | ⚠ none |
| `BFA-01` | `eval/run_eval.py`, evaluator reports (SIMULATED labelling standard) | ⚠ none |

### 4.5 Look-alike Names — Do Not Confuse

| Use this | Not this | Why |
|---|---|---|
| `generate_synthetic_data` | `generate_crm_data` | module name ≠ function name |
| `get_db_connection` | `get_connection` | alias; prefer canonical |
| `normalize_company_name` | `normalize_account_name` | the latter does not exist |
| `extract_phone_digits` | `normalize_phone` | the latter does not exist |
| `generate_phonetic_key` (singular) | `generate_phonetic_keys` | the latter does not exist |
| `clean_domain` / `raw_name` | `cleaned_domain` / `original_name` | aliases on `NormalizedAccount` |
| `pair_id` (`CandidatePair`, `candidate_pairs`) | `candidate_pair_id` | the latter is used in decisions, audit, HITL, payload |
| `hitl_queue_reason` (audit) | `queue_reason` (HITL item) | same value, different field names |
| `billing_country` (dataclass) | `country` (SQL column) | different names for the same fact |
| `CHROMA_PERSIST_DIR` | `CHROMA_PERSIST_DIRECTORY` | the latter is silently ignored |
| `OLLAMA_MODEL` (preflight) | `ADJUDICATION_MODEL_NAME` (runtime) | duplicate settings; can diverge |
| `OLLAMA_EMBED_MODEL` | `EMBEDDING_MODEL_NAME` | the latter is dead |
| `AUTO_PASS_FLOOR` / `AUTO_REJECT_CEILING` (deterministic score) | `POLICY_CONFIDENCE_FLOOR` (LLM confidence) | different scales; never harmonize |
| `BLOCKING_MIN_COMPOSITE_SCORE` (Hop 1 default 0.65) | `run_full_pipeline` `min_score` (0.0) | different defaults on purpose |
| `execute_adjudication_pipeline` | orchestrator Hop 2 loop | two separate Hop 2 implementations |
| Hop 1–4 (pipeline stages) | Phase H0–H4 (build phases) | different numbering systems |
| `is_active` (BOOLEAN) | `account_status` (VARCHAR) | only `account_status` is maintained |

### 4.6 Hop / Phase Vocabulary

- **Hop 1** — deterministic retrieval and blocking (`blocking`, `scoring`, `candidate_pipeline`).
- **Hop 2** — hybrid RAG + local LLM adjudication (`vector_store`, `context_assembler`, `adjudicator`, `adjudication_pipeline`).
- **Hop 3** — deterministic validation and governed write; gates `3a` schema, `3b` factuality, `3c` policy, `3d` reversibility (`governance_pipeline` and gate modules).
- **Hop 4** — confidence cascade and benchmark harness (`orchestrator`, `evaluator`). ⚠ `README.md` describes only 3 hops.
- **Stage 0** — Ollama preflight (`verify_ollama.py`). **Stage 3** — audit/HITL writing (`audit_logger.py` docstring).
- **Phase H0–H4** — build phases recorded in module docstrings and `__spec_version__`.
