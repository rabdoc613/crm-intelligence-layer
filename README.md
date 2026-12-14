# RySD CRM Intelligence Layer v1.0

Deterministic / AI Hybrid Entity Resolution Engine for enterprise CRM duplicate account adjudication across fragmented customer data estates.

## Topology

- **Hop 1:** Deterministic Multi-Source Retrieval & Blocking (SQL + Fuzzy String Matching)
- **Hop 2:** Hybrid RAG + Local LLM Adjudication (Chroma + Ollama / Llama 3.2)
- **Hop 3:** Deterministic Validation & Governed Write (JSON Schema, Factuality Probe, Policy Gate)

## Prerequisites

- Python 3.12+ (activated `.venv`)
- DuckDB >= 0.9.0
- Ollama daemon running locally with `llama3.2:3b` and `nomic-embed-text`

## Environment Setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt