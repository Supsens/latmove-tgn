# Final experiment evidence

**Frozen cross-site release (25 Nov 2026).** For a single mentor-facing comparison, start with [the model ranks](../delivery/results/new_datasets/ranking.csv), [source eligibility](../delivery/results/new_datasets/coverage.csv), and [the transfer guide](../docs/phase2/external-ranking-guide.md). These are separate from the previously used public simulation. Use the project-root [results launcher](../Rebuild-Final-Results.cmd) to regenerate the whole public folder offline. The five-arm study does not imply that every historical architecture has weights compatible with every external source.

The [offline results](offline/provenance.json) are a reproducible snapshot of existing project experiments. Double-click [Rebuild-Final-Results.cmd](Rebuild-Final-Results.cmd) to create another copy in a fresh, timestamped folder in `rebuilds/`. It uses the installed project Python and local archives; it does not retrain a model, open Tracepoint, query a cloud service, or replace an existing report. A successful run prints its exact destination. The final `provenance.json` is written only after the comparisons verify.

The [full simulation scorecard](cloud/external_classical_graph_ablation_attention_v1/comparison.csv) covers 18 non-Kev comparisons on all 90,000 test events. Both Kev heads have [simulation panel results](cloud/external_cpu_panel/accepted_v2/comparison.csv) on the same 512 sampled events as their comparators; the separate LANL panel below covers 1,050 events. These results extend the coverage of the offline snapshot without changing it.

Neither full-stream Kev run produced a validation or test prediction. On each dataset, the two permitted T4 precision settings (FP16 and FP32) failed to reproduce the tuned head's CPU reference scores within the prespecified limits on 96 training rows. The runs stopped there. [Precision-check evidence](cloud/gpu_torchao_repair/STATUS.md) documents why full-stream Kev AP and operating points are unavailable; the panel scores do not replace them.

## Comparisons and their limits

| Experiment | Files | Read as |
|---|---|---|
| Historical LANL authentication-only benchmark | [Means](offline/mentor/historical_benchmark.csv), [40 model-seed results](offline/lanl_historical_per_seed.csv), [model comparison figure](offline/mentor/historical_average_precision.svg) | Five seeds on one chronological subset; 100,700 test rows with 700 labeled positives. The means are recalculated from pinned run metrics, not newly scored predictions. |
| Corrected TGN features and the prespecified 50:50 rarity blend | [Correction](offline/mentor/paired_validation.csv), [rarity blend](offline/mentor/matched_tgn_fusion.csv) | Five-seed, one-epoch case-control **validation** study on one split. Mean AP improved from 0.1052 to 0.2143 with the correction. The rarity blend reached 0.2176, an absolute +0.0033 versus corrected TGN. There is no held-out test here. |
| Focused LANL flow benchmark and hybrid ablations | [Verified flow runs](offline/mentor/focused_flow.csv), [55-run availability](offline/lanl_flow_coverage.csv), [paired ablations](offline/lanl_flow_paired_hybrid.csv) | 19/55 entries verified, including 15/35 core entries; the other 36 are not yet audited in this snapshot. One retrospective 250,050-event cohort with 50 annotation matches; no single average over the incomplete matrix. |
| Prespecified fixed XGBoost + TGN, and logistic controls | [Common full test](offline/lanl_flow_matched_full.csv), [reconstructed fusion comparison](offline/fixed_xgb_tgn_rebuilt/comparison.csv) | Exact same 250,050 retrospective LANL flow test events. XGBoost AP 0.6317, fixed blend 0.0641, matched-11 logistic 0.03265, broader-33 logistic 0.01040, base TGN 0.00187. No claim that blending improved upon XGBoost. |
| Kev annotation-membership validation pilot | [104-row comparison](offline/mentor/kev_annotation_proxy.csv), [recipe and weight](../results_tgn_jev_study/kev_pointer_rtx3050_seed42/README.md) | Released Kev AP 0.5447, tuned head 0.8755, matched logistic 0.9656. The backbone was frozen and only the decision head was tuned on 256 examples. Validation had 52/104 annotation matches, so these numbers aren't operational test AP. |
| Both frozen Kev heads and five comparison arms on the same LANL flow panel | [Exact 1,050-event panel](offline/kev_lanl_panel.csv) | All 50 test annotations plus 1,000 uniformly sampled unmatched test events. Nonweighted AP only, no operating points. The two Kev arms have no full-cohort results in this offline snapshot. |
| Independent public synthetic authentication release | [Classical snapshot](offline/external_classical/comparison.csv), [primary-arm availability](offline/external_classical_primary_coverage.csv) | One simulation, 90,000 test events and 42,300 authored positives. No inference about a second production network. Frozen-LANL logistic transfer and in-domain logistic are distinct fits. |
| Paired external time sensitivity | [Paired AP differences](external_time_sensitivity/paired_ap_sensitivity.csv), [daily counts and AP](external_time_sensitivity/daily_average_precision.csv), [fixed plan](EXTERNAL-TIME-SENSITIVITY-PLAN.md) | 15 natural calendar-day blocks on the same 90,000 external test rows. In all 500 paired day reweightings and each of the 15 original days, TGN and fixed XGBoost/TGN scored below XGBoost, and GraphSAGE scored above TGN. Descriptive for one simulator stream; the empirical ranges are not cross-enterprise confidence intervals. |

The learned temporal hybrid versus the exact expert mean was **+0.000472 AP** for seed 42 and **−0.001696 AP** for seed 43. This sign change and incomplete five-seed coverage do not establish a robust architectural improvement. Historical TGN beat GraphSAGE on mean AP (0.1009 vs. 0.0362) but exceeded it on only 2/5 seeds; GRU led the historical mean (0.1458).

## How to read a metric

AP means noninterpolated average precision across the entire ranking of the stated cohort. A constant score has AP equal to that cohort's label prevalence. The historical LANL test, flow test, retrospective Kev panel, balanced Kev validation pilot, and public simulation have different sampling and prevalences. Do not place their AP values on one leaderboard. For LANL, “positive” means a match to published red-team annotations; “unmatched” means actual attack status is unknown. The examined LANL cohorts are not prospective evidence.

Where provided, precision, recall and F1 use distinct thresholds selected on validation at a target of 1,000 alerts per million, then frozen on test; the realized test alert rate varies. An explicitly missing arm is not a zero. The aligned 1,050-row panel matches test keys for all seven score vectors, but only tuned Kev and matched-11 logistic share the same 256 fit examples and 11 observable auth feature fields.

## Provenance and rebuild

The [manifest](offline/provenance.json) records input and output SHA-256 checksums, the packages used, and which CSVs match the archived releases byte-for-byte. The [mentor notes](offline/mentor/README.md) link the original evidence at its preserved project paths. The [public simulation protocol](../results_tgn_jev_study/external_public/PROTOCOL.md) and [frozen Kev replay protocol](../results_tgn_jev_study/kev_lanl_detection/PROTOCOL.md) describe the cohorts. Large files stay in the project at those paths; this folder is not a self-contained dataset or model-weight distribution.

Two fresh launcher runs reproduced all 14 offline CSVs byte-for-byte, including eight comparisons that also matched their archived releases. Two runs of the time analysis likewise reproduced its three CSVs and manifest byte-for-byte. The integration and related evidence checks passed 21 tests. The regenerated XGBoost/TGN comparison matched all three archived test score vectors exactly after recomputing them from the original validation and test scores.

To rebuild the added time analysis, double-click [Rebuild-External-Time-Sensitivity.cmd](Rebuild-External-Time-Sensitivity.cmd). It reads the saved [classical and graph scorecard evidence](cloud/external_classical_graph_v1/receipt.json) locally without starting a cloud job or writing into the cloud evidence folder.

From the project root (choose a new directory each time):

```powershell
.\results_final_delivery\Rebuild-Final-Results.cmd --out results_final_delivery/rebuilds/review-01
.\results_final_delivery\Rebuild-External-Time-Sensitivity.cmd --out results_final_delivery/rebuilds/time-review-01
.\.venv\Scripts\python.exe -B -m unittest results_final_delivery.test_final_results results_final_delivery.test_external_time_sensitivity -v
```
