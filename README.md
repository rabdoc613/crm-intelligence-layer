# CRM Intelligence Layer v1.0

Three-hop deterministic/AI hybrid architecture for enterprise CRM duplicate account adjudication across fragmented customer data estates.

## Topology

- **Hop 1:** Deterministic Multi-Source Retrieval & Blocking (SQL + Fuzzy String Matching)
- **Hop 2:** Hybrid RAG + Local LLM Adjudication (Chroma + Ollama / Llama 3.2)
- **Hop 3:** Deterministic Validation & Governed Write (JSON Schema, Factuality Probe, Policy Gate)

## Environment Setup

    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
