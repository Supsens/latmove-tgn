# Partial Unraveled results: frozen five-arm comparison

**Result:** On 1,992 eligible authentication events from 10 of 14 source files, the graph ranked **5th of 5 by event average precision (0.00760)**. There were 27 stage-labeled positives (1.36% prevalence). At its original LANL threshold the graph flagged 259 records, matched **0 of 27**, and missed all 27. The other arms also matched no positives at their frozen thresholds. This does not support promoting the graph as a detector.

| Arm | AP | Rank | Flags | Matches |
|---|---:|---:|---:|---:|
| Neural, no graph | 0.01337 | 1 | 0 | 0 |
| Logistic | 0.01320 | 2 | 0 | 0 |
| XGBoost, current event | 0.01190 | 3 | 0 | 0 |
| XGBoost, with history | 0.01025 | 4 | 213 | 0 |
| Temporal graph | 0.00760 | 5 | 259 | 0 |

The graph also ranked last within both the SSH and Windows subsets. Seven of eight SSH hosts had no positive events. The explicit-local-loop subset had four positives across 22 events, graph AP 0.759, but no flags and no actual remote move established by a local edge. The strict resolved-address, non-loop subset had 1,079 events and no positive, so no rank is defined. Another 23 positives have unequal endpoint tokens whose IP-versus-hostname provenance was not retained; do not call them verified cross-host pivots.

All 14 publisher files were initially checksum-verified; the reported partial scope covers all eight SSH files and both dual-role Windows exports from one host. Four Windows exports from three other hosts need inline-label reprocessing and were rate-limited. They are listed as not evaluated in `intake.json`, not counted as zero-event cohorts. The events are **semi-synthetic**; a stage label is not a hostile production incident. No threshold was tuned on this dataset.

The CSV contains per-arm/per-scope comparisons. The Parquet ledger contains only cohort, two endpoint-resolution flags, label and scores, with no timestamps or host IDs. The complete scoped methodology, source links and reproduction notes are in the neighboring `unraveled_shadow/README.md`.
