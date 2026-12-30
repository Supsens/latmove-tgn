# Audited flow results

Descriptive retrospective enriched-LANL evidence.
Thresholds are selected on validation only; test rates can exceed the requested budget.

Verified focused runs: 11/55. Core coverage: 7/35.

| Method | Seed | AP | Recall at 1000/M | False alerts | False alerts/M negative-labeled |
|---|---:|---:|---:|---:|---:|
| tgn_attn | 42 | 0.016255 | 0.2600 | 566 | 2264.0 |
| gru | 42 | 0.011733 | 0.1200 | 284 | 1136.0 |
| tgn_gru_mean | 42 | 0.022882 | 0.2800 | 268 | 1072.0 |
| star_tgn_hybrid | 42 | 0.023353 | 0.3200 | 328 | 1312.0 |
| star_tgn_hybrid_no_risk | 42 | 0.023300 | 0.3200 | 327 | 1308.0 |
| star_tgn_hybrid_no_path | 42 | 0.022923 | 0.3200 | 335 | 1340.0 |
| star_tgn_hybrid_no_sequence | 42 | 0.016255 | 0.2600 | 566 | 2264.0 |
| tgn | 42 | 0.001871 | 0.0000 | 776 | 3104.0 |
| xgboost_supervised | 42 | 0.631668 | 0.7400 | 115 | 460.0 |
| rarity | 42 | 0.000309 | 0.0000 | 0 | 0.0 |
| isolation_forest | 42 | 0.001504 | 0.0000 | 55 | 220.0 |

## Hybrid minus identical-expert mean

- Seed 42: AP difference +0.000472.

Five-seed uncertainty: pending.

No production prevalence, calibrated probability, or matched auth-only flow-benefit claim follows from these results. Missing runs remain in inventory.json.
