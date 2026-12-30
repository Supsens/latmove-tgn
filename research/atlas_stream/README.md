# How sampled history changes LANL event ranking

Restoring prior activity lowered average precision (AP) on the **same 47,298 scoring targets** for all three frozen authentication models. Adding the remaining observed targets then lowered AP again. Only the first comparison can change tagged scores. Both comparisons keep the same 50 archived annotation matches.

This retrospective replay uses seven previously studied intervals from the [LANL authentication release](https://doi.org/10.17021/1179829). Each interval starts at an eight-hour shift boundary with empty memory and includes every second through the last retained tag in that shift. The release and the interval selection limit coverage. The two tagged source hosts, seven selected prefixes and three fits on the same data cannot establish performance on independent incidents, other organizations or typical shifts. Results apply to annotation retrieval. Unmatched alerts have unknown incident status.

## Pooled results

| Fit seed | History | Scored queue | AP | Tagged alerts | All alerts | Median tag rank |
|---:|---|---|---:|---:|---:|---:|
| 42 | Sampled | 47,298 | 0.733988275 | 36 | 64 | 28 |
| 42 | Restored | 47,298 | 0.043631238 | 19 | 781 | 1,260.5 |
| 42 | Restored | 12,550,270 | 0.000160159 | 19 | 202,073 | 323,494.5 |
| 43 | Sampled | 47,298 | 0.749361981 | 43 | 171 | 26 |
| 43 | Restored | 47,298 | 0.069322652 | 19 | 702 | 802.5 |
| 43 | Restored | 12,550,270 | 0.000277193 | 19 | 182,032 | 206,262.5 |
| 44 | Sampled | 47,298 | 0.743223589 | 37 | 72 | 27.5 |
| 44 | Restored | 47,298 | 0.015607640 | 20 | 907 | 1,460.5 |
| 44 | Restored | 12,550,270 | 0.000060788 | 20 | 235,938 | 372,809 |

The first queue in each fit (`sampled`) uses only retained rows for memory and scoring. The second (`history`) gathers exactly those rows from the last queue (`full`), which scores every recorded LogOn in the seven prefixes. Gathering preserves scores and decisions exactly. Consequently, the second comparison changes the competing population and the annotation fraction together. The first comparison holds both fixed. A correction based only on the fraction of positives would miss the first effect. The separate 250,050-event continuous test uses different bounds and initial memory.

## What changed on individual tags

| Seed | Lower score | Worse rank | Lost hit | Gained hit | Hit in both | Miss in both | Empty sampled destination memory among lost hits |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 42 | 37 | 48 | 20 | 3 | 16 | 11 | 15 of 20 |
| 43 | 38 | 47 | 25 | 1 | 18 | 6 | 16 of 25 |
| 44 | 40 | 49 | 20 | 3 | 17 | 10 | 15 of 20 |

Every tag's score changed between `sampled` and `history`. Prior records changed at 39 source endpoints and all 50 destination endpoints. Each endpoint has four slots per event, or 200 across tags. Ages use occupied slots pooled over tags, in seconds. A prior tag means an earlier archived match was present among those records. The model receives no tag indicator.

| Endpoint | History | Occupied slots | Median age | Empty memories | Tags with prior tag |
|---|---|---:|---:|---:|---:|
| Source | Sampled | 131 | 1,209 | 9 | 40 |
| Source | Restored | 172 | 335.5 | 3 | 34 |
| Destination | Sampled | 63 | 991 | 26 | 10 |
| Destination | Restored | 194 | 169.5 | 0 | 6 |

Changes in message identity, age and occupancy occur together. These comparisons cannot isolate a single cause of the score changes. The [source lookup control](../atlas_events/README.md) flags every source with a training tag. It retrieves all 50 tags among 55 sampled or 892 restored rows, giving two-level AP of 0.909091 and 0.056054. This exploratory control exposes repeated sources in the exercise.

## Shift and deletion checks

AP fell at both steps in all 21 shift-by-fit comparisons. At shift start 2,275,200, seed 42 retrieved 14 of 15 tags in 25 alerts, then 8 in 308, then 8 in 74,026. At start 1,929,600 every fit missed the single tag in all three conditions. Alert counts need not increase at each step. For seed 43 at 2,304,000 they fell from 24 to 22 on the fixed queue while hits fell from 11 to 4.

Each deletion removes scored rows and reranks the remaining events with their histories fixed. The order of the three AP values persisted for all 21 single-prefix deletions and all three joint deletions of the two prefixes on day 26 (elapsed seconds divided by 86,400, rounded down). The joint deletion leaves 24 tags. Ranges below are descriptive.

| Condition | AP across single deletions and fits | AP without day 26 across fits |
|---|---:|---:|
| Sampled | 0.647262–0.829035 | 0.472569–0.490444 |
| Restored history on sampled queue | 0.012820–0.085594 | 0.008767–0.020261 |
| All recorded LogOns in prefixes | 0.00004929–0.00038333 | 0.00003279–0.00006406 |

## Reconstruction

Run the arithmetic audit from this directory using Python 3.11 or later. It requires only the standard library and the evidence files here.

```powershell
python -B verify.py
```

The following commands run from the original project root. Full scoring requires the checked local artifacts, including the 132 fragments under `.build/observed-lanl-shifts` extracted by [observed_lanl_coverage.py](../../scripts/observed_lanl_coverage.py). This study reuses those fragments. The reference environment was Python 3.11.15, NumPy 2.4.6, Polars 1.43.2 and Torch 2.11.0+cu128 on CPU with two threads and deterministic algorithms.

```powershell
.venv\Scripts\python.exe -B research/atlas_stream/verify.py --inputs
.venv\Scripts\python.exe -B research/atlas_stream/test_stream.py -v
.venv\Scripts\python.exe -B research/atlas_stream/replay.py --out research/atlas_stream/replay
.venv\Scripts\python.exe -B research/atlas_stream/verify.py --folder research/atlas_stream/replay
```

Setting `ATLAS_STREAM_REPEAT=1` before the tests also runs a complete replay in a temporary directory and compares all evidence hashes. Floating-point output hashes can depend on the runtime.

1. [Replay](replay.py) verifies [input digests](inputs.json), including all three archived partitions, the [frozen authentication fits](../atlas_joint/results/receipt.json) and the [prefix inventory](../atlas_events/receipt.json). It fits the vocabulary only on training observations, checks each archived inclusive threshold against the 100th highest of 100,052 saved validation scores, and performs no refitting or recalibration.
2. Each prefix has consecutive LogOn ordinals and nondecreasing timestamps, with at least one recorded LogOn every second. The replay checks the sampled ordinals and all six passive fields against the restored records. The network uses authentication and logon categories, outcome, self-loop status and prior endpoint messages. Four flow columns are zero. It reads at most four strictly earlier incident records per endpoint. Events at a tied second read the same pre-update state. The [original encoder](../../results_final_delivery/supervised_temporal_shadow/network.py) orders earlier ties by encoded content and role. History persists across fragments and prediction batches of 512.
3. The replay checks every occupied slot for strict precedence. In every prefix it also rescored the first 4,096 restored events without the suffix and the sampled events with shuffled labels. Both checks require bitwise-identical scores. Reference matching after scoring checks the retained tag ordinals, seconds and directed hosts. Interval selection and prior sampling already depend on annotations.
4. [Queue ledger](queues.csv) records 63 threshold-count rows and SHA-256 digests of the ordered little-endian float32 scores. [Context](context.csv) stores the prior LogOn ordinal, age and role of each occupied slot. Roles are +1 for a prior source, −1 for a prior destination and 0 for a self-loop. [Counts](counts.csv) reports the number above and equal to each pooled tag score separately in every prefix, including prefixes that do not contain that tag.
5. [Verifier](verify.py) sums these counts over the selected prefixes. The first rank is one plus the number above, the last rank includes all equal scores. Noninterpolated AP is the mean over tags of the number of tags at or above their score divided by their last rank. The replay independently calculates pooled AP by direct comparisons of score vectors. The verifier checks the [browser summary](summary.json) and [output hashes](receipt.json). This compact audit checks arithmetic and consistency. Reproducing the scores requires the original inputs.
