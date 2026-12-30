# Audited flow results

Descriptive retrospective enriched-LANL evidence.
Thresholds are selected on validation only; test rates can exceed the requested budget.

Verified focused runs: 12/55. Core coverage: 12/35.

| Method | Seed | AP | Recall at 1000/M | False alerts | False alerts/M negative-labeled |
|---|---:|---:|---:|---:|---:|
| tgn_attn | 42 | 0.016255 | 0.2600 | 566 | 2264.0 |
| gru | 42 | 0.011733 | 0.1200 | 284 | 1136.0 |
| tgn_gru_mean | 42 | 0.022882 | 0.2800 | 268 | 1072.0 |
| star_tgn_hybrid | 42 | 0.023353 | 0.3200 | 328 | 1312.0 |
| star_tgn_hybrid_no_risk | 42 | 0.023300 | 0.3200 | 327 | 1308.0 |
| star_tgn_hybrid_no_path | 42 | 0.022923 | 0.3200 | 335 | 1340.0 |
| star_tgn_hybrid_no_sequence | 42 | 0.016255 | 0.2600 | 566 | 2264.0 |
| tgn_attn | 43 | 0.000366 | 0.0000 | 14616 | 58464.0 |
| gru | 43 | 0.007646 | 0.0400 | 492 | 1968.0 |
| tgn_gru_mean | 43 | 0.002558 | 0.0000 | 96 | 384.0 |
| star_tgn_hybrid | 43 | 0.000862 | 0.0400 | 12229 | 48916.0 |
| star_tgn_hybrid_no_risk | 43 | 0.000876 | 0.0400 | 12252 | 49008.0 |

## Hybrid minus identical-expert mean

- Seed 42: AP difference +0.000472.
- Seed 43: AP difference -0.001696.

Five-seed uncertainty: pending.

No production prevalence, calibrated probability, or matched auth-only flow-benefit claim follows from these results. Missing runs remain in inventory.json.
