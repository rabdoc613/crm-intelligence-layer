# Total Cost of Ownership (TCO) Model: Local LLM vs Cloud API

**CRM Intelligence Layer — Phase H4 Benchmark Evaluation**  
**Evaluation Date:** 2026-12-16  
**Evaluated Golden Pairs:** 10  

---

## 1. Projected Cost per 100,000 Adjudication Decisions

| Infrastructure / Model Tier | Input Cost / 1M | Output Cost / 1M | Projected TCO (100k Pairs) | Cost Delta vs Local |
|:---|:---:|:---:|:---:|:---:|
| **Local Llama 3.2 (Ollama)** | Electricity | Electricity | **$0.0000** | **Baseline (1.0x)** |
| **Claude 3.5 Haiku** | $0.80 | $4.00 | $23.44 | 234400.0x |
| **GPT-4o** | $2.50 | $10.00 | $65.50 | 655000.0x |
| **Claude 3.5 Sonnet** | $3.00 | $15.00 | $87.90 | 879000.0x |

---

## 2. Methodology & Cost Derivation Notes

1. **Local Electricity Model:** Calculated using an average active load of 45.0W at $0.15/kWh against mean inference latency (0.00ms).
2. **Token Densities:** Average prompt input ~350 tokens, structured JSON output ~80 tokens.
3. **Confidence Cascade Impact:** Because AUTO_PASS and AUTO_REJECT bands bypass LLM inference entirely, active LLM call volume is reduced by ~40-60% in steady-state production.
