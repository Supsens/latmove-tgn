# Limitations (copy into the paper)

This prototype is a compact temporal-graph IDS, not a replacement for IEEE S&P 2024 systems (Argus, Jbeil).

1. **Labels.** LANL `redteam.txt` is sparse (~749 events) and dominated by foothold host C17693. Edge-level F1 on that file does not measure multi-hop campaign reconstruction. Path quality is reported separately on injected chains.

2. **Model.** The encoder is a compact TGN: GRU memory, harmonic time encoding, and **last-neighbor** aggregation. Full TGN neighbor sampling, TGAT attention, Argus AP-loss, and edge-feature MPNNs are out of scope.

3. **Compute.** Four epochs on a Kaggle T4; 14k-node slice. We did not train on the full 1.65B-event dump.

4. **Operating point.** Validation chooses the best F1 at FPR ≤ 5%. On the Kaggle test split that is ~1,340 alerts/day. A deployed cut must budget false positives (top-k / day), which will drop recall.

5. **Baselines.** XGBoost and Isolation Forest use per-edge features without graph memory. GraphSAGE is a static snapshot. We do not reimplement Euler or Argus; we compare *protocol* (PR-AUC under imbalance) rather than claiming to beat their published AP.

6. **Demo vs paper.** The live console is the smaller local slice (9,954 nodes). Paper tables use the Kaggle fair slice only.
