# Mentor results

These files are rebuilt from archived experiments, not from the synthetic computer replay. Rebuild with `Rebuild-Mentor-Results.cmd` or `Start-Computer-Lab.cmd` in the parent folder. Neither command retrains the models.

## Historical five-seed LANL benchmark

[Download the table](historical_benchmark.csv).

| Model | Mean AP | Mean F1 | Precision | Recall |
|---|---:|---:|---:|---:|
| GRU | 0.1458 | 0.0264 | 0.3170 | 0.0140 |
| TGN without edge features | 0.1039 | 0.0045 | 0.2091 | 0.0023 |
| Base TGN | 0.1009 | 0.0789 | 0.2058 | 0.0506 |
| TGN without memory | 0.0420 | 0.0451 | 0.1595 | 0.0266 |
| GraphSAGE | 0.0362 | 0.0295 | 0.1075 | 0.0171 |
| Isolation Forest | 0.0288 | 0.0000 | 0.0000 | 0.0000 |
| TGN without time encoding | 0.0236 | 0.0116 | 0.0815 | 0.0063 |
| Pair Rarity | 0.0179 | 0.0000 | 0.0000 | 0.0000 |

Base TGN exceeded GraphSAGE on AP in 2/5 seeds despite its higher mean. The leaderboard does not establish statistical superiority.

[Vector figure](historical_average_precision.svg).

- Chronological, sampled LANL subset; not the full dataset or a live efficacy test.
- The five seeds share the same split. Unlabelled events are not verified benign.
- F1, precision and recall use a 1,000 alerts/million validation target, not an equal or guaranteed test alert rate. AP summarizes the full test ranking.
- ROC AUC is not reported in the saved historical comparison.

Sources:

- [results_final_matrix/lanl/lanl_final_summary.csv](<../../../../../../results_final_matrix/lanl/lanl_final_summary.csv>)
- [results_final_matrix/lanl/lanl_per_seed_all.csv](<../../../../../../results_final_matrix/lanl/lanl_per_seed_all.csv>)
- [artifacts/runs_aws/graphsage-s42-b1000-7a7a427c51/manifest.json](<../../../../../../artifacts/runs_aws/graphsage-s42-b1000-7a7a427c51/manifest.json>)

## Corrected TGN features vs. reused-feature control

[Download the table](paired_validation.csv).

Mean validation AP: 0.1052 control vs 0.2143 corrected; 4/5 positive differences.

AP recalculated from all five seeds' archived prediction rows after checking artifact hashes, identical ordered validation and training identities, and the AP in each receipt. No model rerun.

- All five seeds reused the same retrospective case-control validation set.
- One training epoch; no held-out test was accessed. These AP values are not directly comparable to the historical benchmark or the lab replay.

Sources:

- [results_tgn_jev_study/robustness_cpu/summary.json](<../../../../../../results_tgn_jev_study/robustness_cpu/summary.json>)
- [results_tgn_jev_study/robustness_cpu/seed42/receipt.json](<../../../../../../results_tgn_jev_study/robustness_cpu/seed42/receipt.json>)
- [results_tgn_jev_study/robustness_cpu/seed43/receipt.json](<../../../../../../results_tgn_jev_study/robustness_cpu/seed43/receipt.json>)
- [results_tgn_jev_study/robustness_cpu/seed44/receipt.json](<../../../../../../results_tgn_jev_study/robustness_cpu/seed44/receipt.json>)
- [results_tgn_jev_study/robustness_cpu/seed45/receipt.json](<../../../../../../results_tgn_jev_study/robustness_cpu/seed45/receipt.json>)
- [results_tgn_jev_study/robustness_cpu/seed46/receipt.json](<../../../../../../results_tgn_jev_study/robustness_cpu/seed46/receipt.json>)
- [results_tgn_jev_study/robustness_cpu/seed42/training_ids.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed42/training_ids.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed42/validation_predictions.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed42/validation_predictions.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed43/training_ids.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed43/training_ids.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed43/validation_predictions.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed43/validation_predictions.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed44/training_ids.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed44/training_ids.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed44/validation_predictions.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed44/validation_predictions.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed45/training_ids.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed45/training_ids.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed45/validation_predictions.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed45/validation_predictions.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed46/training_ids.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed46/training_ids.parquet>)
- [results_tgn_jev_study/robustness_cpu/seed46/validation_predictions.parquet](<../../../../../../results_tgn_jev_study/robustness_cpu/seed46/validation_predictions.parquet>)

## Matched TGN and pair-rarity ablation

[Download the table](matched_tgn_fusion.csv).

Mean validation AP: rarity 0.020783, corrected TGN 0.214336, fixed fusion 0.217596. Absolute difference vs corrected TGN: +0.003261.

- A pre-specified 50:50 offline average of the corrected TGN and rarity ranks.
- Ranking uses the complete validation score vector, not streaming inference.
- Five seeds, one retrospective slice. No independent holdout or live claim.

Sources:

- [results_tgn_jev_study/mentor_fusion/PLAN-2026-11-24.md](<../../../../../../results_tgn_jev_study/mentor_fusion/PLAN-2026-11-24.md>)
- [results_tgn_jev_study/mentor_fusion/per_seed.csv](<../../../../../../results_tgn_jev_study/mentor_fusion/per_seed.csv>)
- [results_tgn_jev_study/mentor_fusion/provenance.json](<../../../../../../results_tgn_jev_study/mentor_fusion/provenance.json>)
- [scripts/run_mentor_fusion.py](<../../../../../../scripts/run_mentor_fusion.py>)

## Focused LANL network-flow comparison

[Download the table](focused_flow.csv).

Audited coverage: 19/55 planned runs. Compare within a seed; do not average missing entries.

- Retrospective, enriched LANL flow study; seeds are not independent live deployments.
- AP is threshold-free; precision, recall and F1 use the validation-selected target of 1,000 alerts per million. Actual test alert rates can differ.
- Unmatched records are negative-labeled, not confirmed benign.
- XGBoost uses supervised training labels; GraphSAGE was not evaluated in this matrix.
- This is an incomplete five-seed matrix. It does not establish a flow benefit, model superiority or independently held-out detection quality.

Sources:

- [docs/phase2/evidence/kaggle-task1-20261124/audited-inventory.json](<../../../../../../docs/phase2/evidence/kaggle-task1-20261124/audited-inventory.json>)
- [docs/phase2/evidence/notebook-20261115/flow-report-seed42-complete/result-audit.json](<../../../../../../docs/phase2/evidence/notebook-20261115/flow-report-seed42-complete/result-audit.json>)
- [docs/phase2/evidence/notebook-20261115/flow-report-s43-slice02/result-audit.json](<../../../../../../docs/phase2/evidence/notebook-20261115/flow-report-s43-slice02/result-audit.json>)
- [docs/phase2/evidence/notebook-20261115/core-s44-slice01/evidence/result-audit.json](<../../../../../../docs/phase2/evidence/notebook-20261115/core-s44-slice01/evidence/result-audit.json>)
- [docs/phase2/evidence/kaggle-task1-20261124/core-s43-slice03/evidence/result-audit.json](<../../../../../../docs/phase2/evidence/kaggle-task1-20261124/core-s43-slice03/evidence/result-audit.json>)

## Fixed XGBoost and TGN comparison

[Download the table](matched_xgboost_tgn.csv).

- XGBoost (supervised): test AP 0.631668; 37 matched alerts, 115 unmatched.
- Base TGN: test AP 0.001871; 0 matched alerts, 776 unmatched.
- Fixed 50:50 XGBoost + TGN: test AP 0.064094; 18 matched alerts, 494 unmatched.

- Fixed 50:50 mean of each model's right-continuous validation ECDF percentiles.
- No new training. XGBoost uses supervised information and so does the hybrid.
- The same retrospective test events are used for all three arms; not independent.
- Average precision is threshold-free. Other metrics use each validation-frozen rule.
- False alerts are unmatched to the available labels, not known benign events.

Sources:

- [results_tgn_jev_study/xgb_tgn_fixed/PLAN-2026-11-24.md](<../../../../../../results_tgn_jev_study/xgb_tgn_fixed/PLAN-2026-11-24.md>)
- [results_tgn_jev_study/xgb_tgn_fixed/summary.json](<../../../../../../results_tgn_jev_study/xgb_tgn_fixed/summary.json>)
- [results_tgn_jev_study/xgb_tgn_fixed/test_predictions.parquet](<../../../../../../results_tgn_jev_study/xgb_tgn_fixed/test_predictions.parquet>)

## Kev annotation-membership pilot

[Download the table](kev_annotation_proxy.csv).

- Released Kev: annotation-membership AP 0.544694
- Kev with tuned decision head: annotation-membership AP 0.875528
- Logistic regression: annotation-membership AP 0.965552

- Head-only supervision on 256 examples; the pretrained backbone was frozen.
- Balanced retrospective validation (52/104 published positives). This endpoint is not attack probability, or comparable to the TGN test.

Sources:

- [results_tgn_jev_study/kev_pointer_rtx3050_seed42/metrics.json](<../../../../../../results_tgn_jev_study/kev_pointer_rtx3050_seed42/metrics.json>)
- [results_tgn_jev_study/kev_pointer_rtx3050_seed42/validation_scores.csv](<../../../../../../results_tgn_jev_study/kev_pointer_rtx3050_seed42/validation_scores.csv>)
- [results_tgn_jev_study/kev_label_proxy/logistic_validation.parquet](<../../../../../../results_tgn_jev_study/kev_label_proxy/logistic_validation.parquet>)

Kept separate: the Kev annotation-membership pilot, the simulated network activity, and retrospective test/validation results are not interchangeable.
