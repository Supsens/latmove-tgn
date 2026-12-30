# Held-out families in AuthChain

The two AuthChain simulations each contain 120 distinct test paths in four families. This audit uses only the three seeds with retained TGN and GRU checkpoints and predictions. Each fixture therefore contributes 360 path replays per model. The same benign test rows recur across four family slices. These are paired descriptions of two simulations. No independence or deployment inference is assumed.

## Reproduce the tables

With Python 3.11 or later, run `python test_audit.py` in this directory. It re-evaluates the compact score and path ledgers and compares both reports with their saved outputs. This step requires only the standard library. The two compressed JSON files contain event scores, frozen decision rules, predicted paths and input provenance. The standalone check verifies decisions and path metrics from those scores. It does not fit any model.

The complete workspace supports CPU-only reproduction from the repository root. The commands below use separate output paths. The default destination for each script is the released `results` directory.

```powershell
.venv\Scripts\python.exe research/atlas_families/replay.py --out research/atlas_families/recheck
.venv\Scripts\python.exe research/atlas_families/report.py --directory research/atlas_families/recheck
.venv\Scripts\python.exe research/atlas_families/context.py --directory research/atlas_families/recheck
```

The context study can also be reproduced directly from the bundled aliases using `python context.py --portable --out recheck-context`. Output files with matching names in the chosen destination are replaced.

## What the scores mean

* For both fixtures, training ends at hour 32 and validation ends at hour 41. The test horizon ends at hour 48. RDP, SMB, WinRM, PsExec, ScheduledTask and ServiceInstall form the known set. DCOM, PassTheHash, SSH and WMI are absent before testing. Each test slice retains only one of these families and the common background. Each has 30 references.
* Seeds 42, 43 and 44 supply 48 saved TGN and GRU runs. The replay verifies input digests, training-only scaling, validation thresholds, model dimensions, test average precision, true alerts and predicted event sequences. Each CPU checkpoint contains the state after validation. Test event labels are stripped and same-time events are scored before observation. The TGN and GRU each used 32 hidden units and ten epochs with learning rate 0.01. The TGN retained up to ten neighbors.
* The new static GraphSAGE control fits a two-layer link predictor on the training graph with reverse edges for message passing, 32 hidden units, ten epochs and Adam at 0.01. The new XGBoost control uses the eleven standardized causal features and training labels, with 200 depth-four trees and learning rate 0.1. Only XGBoost receives attack labels during fitting. Each control fits once per seed and fixture because all four slices have identical development partitions.
* Each decision rule targets at most 50,000 validation alerts per million rows. Boundary ties that would exceed the target use strict comparison. The test alert count is unconstrained. Path assembly retains alert edges with strictly increasing time, at most 1,800 seconds per gap and no repeated host. It keeps up to 20 extensions per depth by geometric mean score, two to five edges, and removes proper contiguous subpaths.
* `cells.csv`, `models.csv`, `families.csv` and `seeds.csv` give counts and micro-averaged rates. FPR divides false alerts by all negative event replays. A detected path has at least one correctly flagged event. Touch requires at least one true event in a returned path. Adjacent requires a true consecutive pair in one prediction. Exact requires the entire ordered event-ID sequence in one prediction. `delay` is the median time from path start to first correct alert among detected references. `completionDelay` measures the last edge of the earliest completed overlapping prediction, conditional on touch. Both are event-time diagnostics, independent of processing latency. Misses have no delay and never count as early detections. `within300` includes all detected references with delay at most 300 seconds.

| Fixture | Method | Event F1 | FPR | Detected / 360 | Median delay (s) | Touch | Adjacent | Exact |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | TGN | .149 | .0347 | 107 | 113 | 11 | 9 | 0 |
| v1 | GRU | .197 | .0280 | 134 | 88 | 18 | 15 | 0 |
| v1 | GraphSAGE | .043 | .0742 | 21 | 0 | 19 | 19 | 3 |
| v1 | XGBoost | .165 | .0301 | 105 | 110 | 21 | 15 | 0 |
| v2 | TGN | .094 | .0287 | 64 | 82.5 | 6 | 6 | 0 |
| v2 | GRU | .166 | .0273 | 111 | 30 | 15 | 12 | 0 |
| v2 | GraphSAGE | .043 | .0732 | 28 | 192 | 16 | 15 | 0 |
| v2 | XGBoost | .155 | .0345 | 105 | 103 | 12 | 12 | 0 |

Only one distinct two-edge DCOM reference received an alert on every edge, in GraphSAGE on v1 across all three seeds. Alert-only reconstruction cannot recover a complete path when even one required event is missing. The example `dcom-p0005` on v2, TGN seed 42, had flags on steps 1, 3 and 4. Steps 3 and 4 formed the only connected prediction.

## Offline context sensitivity

`context_models.csv` and `context_cells.csv` reopen the same observations for an exploratory five-path review queue. This changes both the search and the workload relative to the alert-only pipeline. It enumerates every directed two-to-five-edge path with the same time and host constraints, including failed attempts. It removes proper contiguous subpaths and ranks the remaining candidates by model geometric mean. A second candidate set requires one known principal throughout. TGN peak uses the highest event score. The shortest-gap control uses ascending mean gap between events. Score ties resolve by SHA-256 of the ordered event identifiers. Uniform expected exact hits equal five times the fraction of exact candidates within each queue. The same five paths from a deterministic control recur across seed replays. Equal path counts can involve different numbers of event reviews.

In 60 principal-consistent reviews per fixture, TGN geometric mean recovered 9 and 5 exact paths, TGN peak recovered 32 and 20, and shortest mean gap recovered 36 and 24. Uniform selection would average 29.75 and 19.72. A complete reconstruction can therefore arise from simple continuity and timing constraints. Both simulations assign disjoint principal pools to positives and negatives, preserve one principal across every labeled path, and include benign chains sharing a principal. Only equality is used, with no account-name features. The design strongly favors continuity and cannot establish transfer to other environments.
