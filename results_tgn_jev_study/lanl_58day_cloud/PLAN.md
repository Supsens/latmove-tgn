# LANL full-release cloud audit

Attach the public Kaggle Parquet conversion privately and compare every mounted file's footer row count and relative timestamp bounds to the published release and independent raw-source counts. Check the parsed red-team rows against the normalized official source digest, including duplicates. Footer agreement demonstrates coverage, not raw-byte identity.

Optional CPU-only baseline: fit a frequency table for low-cardinality logon profiles on relative days 0–14, freeze a 1,000-per-million alert ceiling on days 14–21, and score every eligible LogOn from day 21 to the final input row. Reconcile published keys by exact timestamp/user/directed hosts and remove ambiguous matched rows. Report days 21–30 and 30+ separately; no published label does not prove benign status. Set a strict cutoff when score ties prevent attaining the alert target. Do not compare directly with the sampled Kev benchmark.

- [x] Write a synthetic failure-first test for the known-label and duplicate-handling contract, the source coverage checks, threshold tie handling, and no-positive late-period metrics.
- [x] Implement the offline CPU tool and private Kaggle notebook metadata. Auditor saves evidence before attempting an optional full authentication scan.
- [x] Verify synthetic fixture results.
- [ ] Run the census online only if the user requests it; no job has been submitted.
