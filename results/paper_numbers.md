# Paper numbers (Kaggle, real LANL dumps)

Slice: red-team-related hosts, reservoir-sampled benign across the full attack window (no early-benign / late-only-mal gap).
Events: 4,046,546 · nodes: 14,007 · labeled red-team auths: 706 (train 353 / val 141 / test 212).
Time range: t=64,487–2,599,977. Device: Kaggle T4.
Threshold: best F1 on validation with FPR <= 0.05.
Baseline features: log1p(per-host idle) + edge fields. Not global file `dt`.

| Model | F1 | PR-AUC | ROC-AUC | FPR | Recall | Detection delay (s) |
| --- | --- | --- | --- | --- | --- | --- |
| TGN | 0.026 | 0.028 | 0.832 | 0.0096 | 0.373 | 494 |
| XGBoost | 0.004 | 0.001 | 0.820 | 0.0012 | 0.009 | 72,485 |
| IsolationForest | 0.000 | 0.000 | 0.388 | 0.0186 | 0.000 | 745,301 |
| GraphSAGE | 0.004 | 0.002 | 0.877 | 0.0103 | 0.057 | 451 |

TGN training (train split): epoch 4 loss 0.064, mean risk malicious 0.517 vs benign 0.015.

## How to write this

- Test base rate is 212 / 607,088 ≈ 0.035%. Random PR-AUC is ~0.00035. TGN PR-AUC 0.028 is about 80× random. That is the headline ranking number, not F1.
- F1 is low for every model at this rarity. Do not apologize for 0.026; compare it to XGB 0.004 and IF 0.000 on the same operating point.
- GraphSAGE has a higher ROC-AUC (0.877 vs 0.832) because ROC is dominated by easy negatives. On PR-AUC (rare-event ranking) TGN is an order of magnitude better (0.028 vs 0.002).
- Isolation Forest is worse than chance on ROC (0.388) and recall 0. This kills the “unsupervised per-connection anomaly detector is enough” baseline.
- XGBoost recall 0.009 and delay ~20 hours: it almost never fires on later red-team auths once the slice artifact is gone.
- TGN delay 494s vs GraphSAGE 451s: similar speed; TGN catches more of the campaign (recall 0.37 vs 0.06).

Copy `roc.png`, `metrics.csv`, `tgn_history.json`, and `tgn.pt` from `/kaggle/working` into this folder / `checkpoints/`.
