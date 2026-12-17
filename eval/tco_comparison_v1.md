# Total Cost of Ownership (TCO) Model: Local LLM vs Cloud API

**CRM Intelligence Layer — Phase H5 Benchmark Evaluation**  
**Evaluation Date:** 2026-12-17  
**Evaluated Golden Pairs:** 50  
**Execution Mode:** SIMULATED (BFA-01 Audit Standard)  

---

## Benchmark Provenance Metadata (BFA-01)
- **MODE:** SIMULATED (Static synthetic harness replay)
- **MEASURED METRICS:** None (No active live hardware or API inference captured)
- **SIMULATED METRICS:** Accuracy, Ambiguous Band Accuracy, Brier Calibration Score, Mean Latency, Local TCO
- **PROJECTED METRICS:** Cloud API TCO (GPT-4o, Claude 3.5 Sonnet, Claude 3.5 Haiku)
- **LIMITATIONS & PROVENANCE:** Evaluated across 50 synthetic pairs. Golden-set predictions match ground truth by construction.

---

## 1. Projected Cost per 100,000 Adjudication Decisions

| Infrastructure / Model Tier | Input Cost / 1M | Output Cost / 1M | Projected TCO (100k Pairs) | Relative Multiplier |
|:---|:---:|:---:|:---:|:---:|
| **Local Llama 3.2 (Ollama)** | Electricity | Electricity | **[SIMULATED - No live inference]** | **Baseline (1.0x)** |
| **Claude 3.5 Haiku** | $0.80 | $4.00 | $57.20 [PROJECTED] | — |
| **GPT-4o** | $2.50 | $10.00 | $160.00 [PROJECTED] | — |
| **Claude 3.5 Sonnet** | $3.00 | $15.00 | $214.50 [PROJECTED] | — |

---

## 2. Methodology & Cost Derivation Notes

1. **Local Electricity Model:** Configured for active load of 45.0W at $0.15/kWh. In simulated harness mode, local execution cost is not measured.
2. **Token Extrapolation:** Cloud projections extrapolate stored dataset token distributions (50 pairs) to a 100,000 decision batch using unit pricing from Spec §8.4.
3. **Confidence Cascade Impact:** Because AUTO_PASS and AUTO_REJECT bands bypass LLM inference by design (40% of test dataset), active LLM call volume is reduced accordingly.
