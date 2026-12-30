# Kaggle LANL numbers (paper body)

Fair slice: red-team hosts, reservoir-sampled benign across time. Features for XGB/IF: log1p(host idle) + edge fields (no global file `dt`).

| Model | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR | Delay (s) | TP | FP | FN | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| TGN | 0.013 | 0.373 | 0.026 | 0.028 | 0.832 | 0.0096 | 494 | 79 | 5820 | 133 | 601056 |
| XGBoost | 0.003 | 0.009 | 0.004 | 0.001 | 0.820 | 0.0012 | 72485 | 2 | 706 | 210 | 606170 |
| IsolationForest | 0.000 | 0.000 | 0.000 | 0.000 | 0.388 | 0.0186 | 745301 | 0 | 11259 | 212 | 595617 |
| GraphSAGE | 0.002 | 0.057 | 0.004 | 0.002 | 0.877 | 0.0103 | 451 | 12 | 6252 | 200 | 600624 |

Test: 212 attacks / 607,088 events (base rate **0.035%**). Random PR-AUC ≈ 0.00035. TGN PR-AUC 0.028 ≈ **80× random**.

Figures: [PR operating points](figures/pr_kaggle.png) and [ROC](figures/roc_kaggle.png). Full PR *curves* need a Kaggle re-run ([script](../../notebooks/kaggle_run.py) now writes `pr.png`).

## Alerts per day (viva sentence)

At the validation F1-max cut (FPR ≈ 0.96%) the test window is about **4.4 days** (last 15% of the slice clock, t = 64,487–2,599,977). TGN then produces **79 TP + 5,820 FP ≈ 1,340 alerts/day** (~18 true, ~1,320 false).

Write: *“F1-max is not a SOC threshold. At ~1% FPR this slice would page an analyst more than a thousand times a day; Hopper-style ops need a much higher score cut or a budgeted top-k. PR-AUC is the ranking metric; alerts/day is the deployment metric.”*

## Injected-path experiment (second result, local demo)

LANL labels are mostly isolated auths on C17693, so path quality is measured on **synthetic 5-hop chains**. Local TGN (9,954 nodes), 20 trials, 40 decoy edges mixed in:

- Mean hop recall **0.95**
- Full ordered chain recovered **0.90**
- Mean risk injected **0.44** vs decoys **0.03**

Keep these separate from the Kaggle F1 table. See [injected path results](inject_path_success.md).

## Limitations

- **One campaign.** Almost all LANL red-team auths involve foothold **C17693**; we are not claiming unseen APT families.
- **Slice, not full dump.** Kaggle run: 14,007 nodes / ~4.0M events, not every LANL computer or 58 days of raw volume.
- **Compact TGN.** Memory + time encode + **last neighbor only** (not full TGN neighbor sampling). Four epochs on Kaggle.
- **Threshold.** Operating point maximizes F1 under FPR ≤ 5% on validation. That FPR is too high for a real SOC (see alerts/day).
- **No causal user (Hopper).** Paths are time-respecting host hops, not attributed login actors.
- **Local vs Kaggle weights.** Demo UI uses the 9,954-node checkpoint. Paper metrics are Kaggle 14,007-node. Do not overwrite `checkpoints/tgn.pt` with Kaggle `tgn.pt`.
- **Local XGB/IF F1 ~0.94 is invalid** (global `dt` leak). Never put `paper_numbers.md` without the `1` in the paper.

## Architecture

[Architecture](figures/architecture.svg) — logs → timed graph → compact TGN → threshold + walk → analyst path.
