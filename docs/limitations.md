# Limitations (copy into the paper)

This prototype is a compact temporal-graph IDS, not a replacement for IEEE S&P 2024 systems (Argus, Jbeil).

1. **Labels.** LANL `redteam.txt` is sparse (~749 events) and dominated by foothold host C17693. Edge-level F1 on that file does not measure multi-hop campaign reconstruction. Path quality is reported separately on injected chains.

2. **Model.** The encoder is a compact TGN: GRU memory, harmonic time encoding, and **last-neighbor** aggregation. Full TGN neighbor sampling, TGAT attention, Argus AP-loss, and edge-feature MPNNs are out of scope.

3. **Compute.** Four epochs on a Kaggle T4; 14k-node slice. We did not train on the full 1.65B-event dump.

4. **Operating point.** Validation chooses the best F1 at FPR ≤ 5%. On the Kaggle test split that is ~1,340 alerts/day. A deployed cut must budget false positives (top-k / day), which will drop recall.

5. **Baselines.** XGBoost and Isolation Forest use per-edge features without graph memory. GraphSAGE is a static snapshot. We do not reimplement Euler or Argus; we compare *protocol* (PR-AUC under imbalance) rather than claiming to beat their published AP.

6. **Demo vs paper.** The live console is the smaller local slice (9,954 nodes). Paper tables use the Kaggle fair slice only.

---

## v2 addendum (strict split)

**The v1 evaluation protocol was invalid.** `time_splits` cut positives at 50/70% of the label
sequence but negatives at 70/85% of the event sequence. Those boundaries are different wall-clock
times, so the "test" split was not a time slice: 165 of its 212 test positives occurred before
*every* test negative, and the training set contained benign traffic recorded after the attacks
being scored. v2 replaces it with `strict_time_splits` — one wall-clock boundary for all events —
and the slice builder now asserts `leak_check_positives_before_first_test_negative == 0`.

Consequences to keep in mind when reading any v1 artifact in this repo:

* v1 absolute PR-AUC values (`results/metrics1.csv`, `paper_numbers1.md`, the PR/ROC figures and
  the compiled paper PDF) are **not comparable** to v2 or to external work.
* `results/split_leak_ablation.md` shows raw AP is 4.2x higher on the legacy split, but its base
  rate is also 5.7x higher; normalised as lift over random the strict split is *better*. So the
  legacy number is not simply "inflated" — it is measured against a different denominator and is
  therefore meaningless, in either direction.
* The strict cut retains only 75 of 706 labels in test, because the LANL campaign is front-loaded
  (median label at ~45% of the stream). At n=75, recall is roughly +/-10 points.
* Baselines have **not** been re-run under the strict split. v2 has no model comparison table.
* The paper PDF still reports v1 numbers and has not been regenerated.
