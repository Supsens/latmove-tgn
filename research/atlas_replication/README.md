# Conditional replication on 100 fresh AuthChain futures

The [locally hashed protocol](PROTOCOL.md) fixed the seed schedule, methods, budgets and primary paired comparison before the fresh simulations. We already knew the simulator and the results on the [earlier two mixed timelines](../atlas_decoder/README.md). The protocol was followed without deviations.

## Exact matches in 20 reviews

**Including TGN scores improved the average by 0.37 and 1.09 exact paths on the two full configurations.** Gains were smaller after thinning. The last column compares the two separately fitted, frozen linkage models and gives a paired 95% interval. All values are means across 50 futures per configuration.

| Stream | References | Linkage + TGN | Linkage | Type boundaries | Shortest gap | Peak TGN | Gain over linkage |
|---|---:|---:|---:|---:|---:|---:|---:|
| v1 full | 120 | 16.89 | 16.52 | 15.10 | 1.44 | 2.07 | +0.37 [0.11, 0.65] |
| v2 full | 120 | 14.81 | 13.72 | 11.82 | 0.92 | 1.42 | +1.09 [0.70, 1.47] |
| v1 sparse | 4 | 3.49 | 3.40 | 3.48 | 1.04 | 0.69 | +0.09 [0.02, 0.18] |
| v2 sparse | 4 | 2.03 | 1.94 | 1.40 | 0.30 | 0.21 | +0.09 [−0.10, 0.27] |

The primary model recovered 14.1% and 12.3% of the full references. With four references, recall rose to 87.3% and 50.7%, while the fraction of exact proposals in 20 reviews fell to 17.5% and 10.1%. In sparse v1 the paired comparison tied in 36 of 50 futures. In sparse v2, 11 of 150 primary runs returned zero exact matches, including one future where all fits failed. No primary run in the other three conditions returned zero.

At **80 event positions**, Linkage + TGN averaged 22.31 and 19.17 exact matches on full v1 and v2. Paired gains were +1.57 [1.25, 1.91] and +1.11 [0.79, 1.43]. The sparse means were 3.78 and 2.88, with gains of +0.04 [−0.01, 0.11] and +0.08 [−0.04, 0.21]. These budgets allow different numbers of reviews.

## What the queue could recover

All references appeared in every [proposal inventory](results/coverage.csv). The full inventories averaged 1,797 and 2,684 paths, with 1.36 and 0.90 expected exact matches in 20 uniform reviews. Sparse inventories averaged 145 and 402 paths, with uniform expectations of 0.59 and 0.21. No passive sequence hash required the ordinal fallback.

On full streams, a mean of 49.26 and 28.57 references had an alert somewhere. Requiring every step to alert left at most **0.073 and 0.020 exact paths on average**. In 139 and 147 of 150 runs respectively that ceiling was zero. In sparse runs, at least one event alerted on a mean of 0.76 and 0.48 references, with zero fully alerted references in every run. The coverage table gives the corresponding 20-slot ceilings for review requiring any alert or all alerts. This bound applies only when selection requires alerts.

## Design and interpretation

For each configuration, 50 independent generator seeds each supply a seven-hour test interval appended to the original 41-hour history. The first 32 hours fixed the TGN training and event scalers. The next nine supplied the original alert thresholds, post-validation memories and two supervised logistic sequence models. We kept all of these fixed, including the original alert comparison operators. New simulation rows before hour 41 are discarded. Ordinals start at 4,074 in v1 and 5,800 in v2 within each draw. Original generator IDs never enter the event model.

**Post hoc boundary audit.** The new backgrounds are generated independently of the retained history. No original scenario or fresh reference straddled hour 41. A few fresh background sequences had earlier steps outside the retained interval. Only their tails appeared in both densities, affecting 19 background sequences in 18 v1 futures and 32 in 21 v2 futures. The [boundary test](test_replication.py) reproduces these counts.

The [supplemental comparison](results/boundary.csv) uses the same frozen fit rows without retraining or rescoring. Among the 32 v1 and 29 v2 futures with no split background sequence, full-stream gains at 20 reviews were +0.53 [0.22, 0.88] and +0.98 [0.51, 1.44]. In the remaining futures they were +0.09 [−0.33, 0.52] and +1.24 [0.59, 1.87]. This exploratory comparison cannot establish a causal effect of cutting a sequence. It follows the same paired bootstrap within each group, using `boundary/0/bootstrap` for no splits and `boundary/1/bootstrap` for one or more splits as the suffixes in the protocol's seed formula.

Each full stream contains background events and 30 references per withheld name. Its paired sparse stream retains the same background and one uniformly chosen complete reference per name, preserving the original ordinals. Simulator membership is used to thin the stream retrospectively. Each replay starts over from the archived state. All events within one second are scored from earlier seconds before updating. We recompute the scores after thinning.

Proposals join two to five host-contiguous attempts with distinct hosts and gaps of 1–1,800 seconds. Both linkage methods use timing, relay competition, sequence boundaries and sign-in type consistency. The primary adds peak TGN risk and mean log risk. The type-boundary rule prioritizes consistent type pairs without matching extensions, then other consistent sequences, then the remainder. Within each group it favors shorter mean gaps. The same proposals enter every method, with passive hashes deciding ties. No method uses account consistency. Only the event scorer operates online. The sequence rankers can inspect later events in the same interval.

Each [fit row](results/fits.csv) counts exact ordered matches, including zero. The budgets charge either 20 whole proposals or the longest prefix fitting 80 event positions, charging repeats. [Mean estimates](results/means.csv) and [paired effects](results/paired.csv) average fit seeds 42–44 within each future before summarizing its configuration and density. The central 95% percentile intervals use 20,000 resamples of 50 whole futures. They are marginal and conditional on the frozen histories, mapping, weights and simulation law. Win, tie and loss counts compare future means. `any_hit` gives the fraction of the 150 fit–future combinations with at least one exact review. `zero_draws` counts futures with no match under any fit.

These simulations reuse host roles and sign-in types. Their reference and background sequences overlap in observable patterns. The labels share a sequence law that preserves sign-in types. Every candidate can overlap others. Removing references also changes history and the competing proposals. The paired densities cannot isolate the effect of prevalence. This replication adds no independent training histories, new scenario mechanisms or real incidents.

## Reproduce or inspect

From the repository root with Python 3.11+, these commands need only the standard library and this directory. The second command verifies the post hoc supplement separately, keeping the original receipt unchanged.

```powershell
python -B research/atlas_replication/verify.py
python -B research/atlas_replication/boundary.py
python -B research/atlas_replication/test_replication.py -v
```

[verify.py](verify.py) and [generation.py](generation.py) independently regenerate both original CSV digests, all fresh input digests, sparse selections and ordinal lists. Starting from the archived event scores, they reconstruct all paths, ranks, ceilings, review counts and paired resamples. The [ledger](results/ledger.json.gz) stores the generator seeds, score bytes as little-endian float32 in base64 by retained ordinal, SHA-256 digests of the full queues, and the frozen coefficients and cutoffs. The [receipt](results/receipt.json) binds the outputs to the protocol and scoring scripts.

Recomputing the event scores needs the project environment, original scenario-run checkpoints, manifests, and unchanged family and decoder archives. The optional checkpoint test checks the original mixed scores and replays the last and first paired futures in reverse order. The remaining commands produce and verify a fresh full run. The replay writes a checkpoint every five draws and accepts `--resume` with the same output folder.

```powershell
$env:ATLAS_REPLICATION_CHECK = '1'
.venv/Scripts/python.exe -B research/atlas_replication/test_replication.py -v
$out = 'research/atlas_replication/repeat'
.venv/Scripts/python.exe -B research/atlas_replication/replay.py --out $out
.venv/Scripts/python.exe -B research/atlas_replication/analyze.py --folder $out
python -B research/atlas_replication/verify.py --folder $out
```
