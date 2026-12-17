# RySD CRM Intelligence Layer v1.0

Deterministic / AI Hybrid Entity Resolution Engine for enterprise CRM duplicate account adjudication across fragmented customer data estates.
┌──────────────────────────────────────────────────────────────────────────┐ │ HOP 1 — DETERMINISTIC MULTI-SOURCE RETRIEVAL & BLOCKING (SQL) │ │ • DuckDB cross-silo relational queries (Accounts, Tickets, Subscriptions)│ │ • Double Metaphone phonetic indexing & normalized token blocking │ │ • Fuzzy string scoring (Jaro-Winkler, Levenshtein, Address, Phone) │ │ • Tri-band confidence cascade: AUTO_PASS | AMBIGUOUS | AUTO_REJECT │ └────────────────────────────────────┬─────────────────────────────────────┘ │ ┌────────────────────────────────────▼─────────────────────────────────────┐ │ HOP 2 — HYBRID RAG + LOCAL LLM ADJUDICATION │ │ • Persistent Chroma vector retrieval over support tickets & notes │ │ • SQL facts + vector context prompt assembly (no LLM ID pre-filtering) │ │ • Ollama / Llama 3.2 local structured JSON decision inference │ └────────────────────────────────────┬─────────────────────────────────────┘ │ ┌────────────────────────────────────▼─────────────────────────────────────┐ │ HOP 3 — DETERMINISTIC VALIDATION & GOVERNED WRITE (ACID) │ │ • Gate 3a: Strict JSON Schema Verification │ │ • Gate 3b: Entity Factuality & Provenance Cross-Check │ │ • Gate 3c: Enterprise Policy Rules ($250k ARR floor, Cross-Region) │ │ • Gate 3d: Action Reversibility Safety Check │ │ • Gate 3e: Atomic DuckDB commit + append-only audit logging & HITL queue │ └──────────────────────────────────────────────────────────────────────────┘


---

## Prerequisites

- **Python 3.12+** (active virtual environment recommended)
- **DuckDB >= 0.9.0**
- **Ollama daemon** running locally (`http://localhost:11434`) with models:
  - Adjudication: `llama3.2:3b`
  - Embedding: `nomic-embed-text`

---

## Environment Setup

```bash
# 1. Clone repository & initialize virtual environment
python3.12 -m venv .venv
source .venv/bin/activate

# 2. Install pinned dependencies
pip install -r requirements.txt
Multi-Model Preflight Verification
Before running production pipelines or live inference, verify local Ollama model availability:

bash

# Verify Ollama server and models
curl -s http://localhost:11434/api/tags | grep -E "llama3.2:3b|nomic-embed-text"
Production CLI Execution
1. End-to-End Orchestration Pipeline
bash

# Run complete 3-hop pipeline on default synthetic dataset
python main.py

# Run dry-run simulation (verifies 0 DB writes & 0 vector store mutations)
python main.py --dry-run
2. Golden Set Benchmark & Calibration Harness
bash

# Run 50-pair golden benchmark evaluation
python -m eval.run_eval

# Run dry-run evaluation report generation
python -m eval.run_eval --dry-run
Test Suite Execution
Run the hermetic test suite across all 4 waves and integration seams:

bash

# Execute entire test suite with coverage
pytest -q --cov=src --cov=eval --cov-report=term
Technical Debt & Specification Changes
See docs/SPEC_CHANGES.md for the ratified architectural debt log:

DEF-009: Hop 1 Address Similarity Levenshtein Proxy (Deferred to Phase H5)
DEF-010: Chroma Vector Store Incremental Re-Embedding Invalidation Boundary (Deferred to Phase H5) EOF

---
