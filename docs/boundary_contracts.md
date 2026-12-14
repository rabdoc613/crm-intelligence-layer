# Boundary Contracts & Error Handling

## 1. Config Boundary (`config.py`)
- **Inputs:** OS environment variables + `.env` file via `PROJECT_ROOT`.
- **Validation:** Pydantic v2 `Settings` with positive timeout constraints (1–3600s) and scheme validation (`http://`, `https://`).
- **Failure Behavior:** Raises `ConfigurationError` (Exit code 1).

## 2. Daemon Boundary (`verify_ollama.py`)
- **Inputs:** HTTP GET against `/api/tags`.
- **Output:** Frozen, immutable `PreflightReport`.
- **Failure Behavior:**
  - Network unreachable / timeout: Returns `PreflightReport(server_running=False)` (Exit code 2).
  - Malformed JSON / missing `models` key: Raises `MalformedResponseError` (Exit code 2).
  - Missing model tags: Returns `PreflightReport(generation_model_available=False)` (Exit code 1).

## 3. Database Ingestion Boundary (`ingest.py`)
- **Inputs:** `data/synthetic/*.csv` (accounts, tickets, subscriptions).
- **Validation:** CSV headers checked against `PRAGMA table_info` before any write.
- **Atomicity:** All table inserts execute within a single `BEGIN TRANSACTION ... COMMIT` block.
- **Failure Behavior:** Any SQL/cast failure triggers immediate `ROLLBACK` and raises `IngestionError` (Exit code 2).
