# External authentic-model arm runner implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement task-by-task.

**Goal:** Fit real registered project models online on the publisher's 180,000-event authentication simulation and publish comparable row-level predictions.

**Architecture:** The converter produces one immutable chronological, auth-only dataset shared by all stages. The arm adapter validates the converter output, then loads exact project implementations from the SHA-256-pinned November source in the private Kaggle dataset. Independent CPU stages avoid delaying classical results for graph work; the downstream scoreboard owns XGBoost+TGN fusion.

**Tech stack:** Python, Polars, NumPy, scikit-learn, XGBoost, PyTorch/PyG, existing LatMove models and checkpointed trainers, private Kaggle CPU notebooks.

**Spec:** `../PROTOCOL.md`. No full-grid retraining, rank-driven tuning, local fitting, or manuscript edits. No headers or payloads of raw labels are fed into model inputs except supervised training labels. Both scored partitions preserve every held-out event exactly once.

## Fixed recipe

- Seed 42; logistic L2 C=1, lbfgs tolerance 1e-8, 2000 max iterations and no weighting; original XGBoost defaults (200 hist trees, depth 4, LR 0.1), no weighting. Train-only shared population z-scaling on exactly 11 auth features.
- Original graph and temporal trainers, hidden dimension 32, LR .001 (GraphSAGE .01), max 3 epochs, validation early-stop patience 2, eligible validation AP checkpoint selection. CPU, one native/BLAS thread. These are fixed caps for the external benchmark, not the November 20-epoch grid.
- Stages: `classical` (logistic, XGBoost, rarity, isolation); `graph` (base TGN, static GraphSAGE); `attention` (standalone GRU and attention TGN, then true same-expert average, learned STAR and ablations); `ablation` (base TGN no-time/no-memory/no-edge-features), as quota permits. Train each expert once per split/recipe, reuse it for its dependent hybrid heads. No flow inputs. Use original validator's 1,000 alerts/million, strict on budget-crossing cutoff ties.

## Files and verification

- [x] Write adapter tests in `test_external_arms.py`: reject label columns as features; verify identities remain ordered and equal-time batches are complete; assert no label leakage into observation; verify stage slugs partition non-ensemble arms.
- [x] Run focused local structural tests without any fit (red: missing runner; green: four pass). The experiment delegates the cloud-only gate to the archived `require_cloud`.
- [x] Implement shared recipes, prepared contract, train/shard score loop and immutable per-arm manifests in `run_external_arms.py`. Use the official dataset converter and only the original implementations for graph and temporal arms. Publish `validation_predictions.parquet` and `test_predictions.parquet` in per-arm folders with `event_id`, `timestamp`, `label`, `anomaly_score`, plus a completion marker and SHA-256 hashes.
- [x] Implement `build_kaggle_arms.py` to embed the adapter/config, mount the preparer's pinned normalized output and pinned source, and record Linux cloud execution. Notebook uses available Kaggle CPU; never submit additional paid/public work.
- [ ] Push stage notebooks, verify results against converter row identity and recorded metrics using the scoreboard, and report any errors or incomplete stages without inferring metrics.

Ruling: verified preparer output gives 71,891 train, 18,109 validation, and 90,000 test rows, not evenly divided nominal day counts; retain every row and pin all three output hashes. Attach immutable preparer notebook version 1 directly once complete. The classical notebook also calls the independent frozen-LANL logistic control without any target-domain fitting.
