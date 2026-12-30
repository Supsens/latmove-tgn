# Retention sensitivity on all 14 Unraveled files

Retaining every stage tag reduced AP relative to uniform sampling with the same write volume in **46 of 48 paired comparisons**. None of the 150 fitted-model runs retrieved a tag at its frozen threshold. Every condition scored the same 3,448 events, including all 27 eligible tags. These descriptive comparisons reuse the same events, models and eight draws.

| Background retained | Tagged and matched writes | Uniform writes | Tagged AP | Matched AP | Uniform AP | Tagged above matched |
|---|---:|---:|---:|---:|---:|---:|
| 1% | 61 | 34 | 0.004430556 | 0.006416747 | 0.008867466 | 0/24 |
| 10% | 370 | 346 | 0.004161893 | 0.005438430 | 0.005635052 | 2/24 |

Full history gave mean AP 0.004168200 and 856.33 alerts. Disabling both graph pools gave mean AP 0.007369880 and 337 alerts. At 1%, tagged and matched histories gave 45.46 and 51.83 mean alerts respectively. At 10% these means were 173.46 and 182.25. AP is the average of per-run, complete-tie AP values. [Run-level data](results/runs.csv) include score changes, changes of at least 0.01, gained and lost decisions, and tagged changes. [Summary statistics](results/summary.json) include ranges and paired differences.

## What changed

The [supplement plan](design.json) followed the [ten-file retention study](../../atlas_external_history/README.md) and the [full transfer study](../README.md). The first nine clocks retain their original order, masks and output scores under every condition. The additional clocks follow them for deterministic randomization and hashing only. These three clocks have zero eligible tags. Their additional 1,456 reference events affect the rank denominator, and within each draw and rate they have identical schedules across the three sampling rules. No clock shares model history with any other. No additional positive evidence is gained. All tags remain local or unresolved, and 45 tagged Windows successes without a usable source remain excluded.

## Write rules

Each clock starts cold. Using the three authentication-only LANL fits at seeds 42–44, score before writing any observation from the same second. Keep up to four retained earlier incident messages per endpoint. Full writes all events. For each of eight draws, the tagged arm writes all P tags and a uniform sample of r times the N − P remaining observations. The matched arm writes that same total uniformly among all N positions. The uniform arm writes r times N positions. Round each clock's quota to the nearest integer, halves up. A write counts even at the last second. All tags remain scoring targets regardless of selection.

The sampler uses the [original seeded shuffles](../../atlas_external_history/replay.py) for site `unraveled`, with the [clock order](design.json) indexed from zero. The two label-blind arms use a common permutation, and the lower rate nests within the higher. The tagged selector consumes the separate non-tag permutation in arrival order on clocks with tags. The matched total conditions retrospectively on P and N, without using future tag locations. Timing, endpoints and retained message contents can differ. The graph-disabled comparison reruns the same weights at every schedule and must give identical scores. These are retrospective sensitivity checks with known annotations. They cannot establish operational sampling effects, causal effects or independent incident recovery.

## Verification

From the project root, the following offline command needs only the standard library, this folder, the adjacent full-transfer evidence and the verifier from the earlier study.

```powershell
python -B research/atlas_unraveled/retention/verify.py
```

It reconstructs all 576 [write schedules](results/schedule.csv), verifies the prior 432 mask and 150 score-prefix digests, recomputes all 150 rankings and paired change counts from the [packed ledger](results/ledger.json.gz), checks disabled [score tiers](results/patterns.csv), and checks all full-history tiers against the parent transfer scores. The compact ledger contains outcome bits, score-group endings, decision bits and paired count tables as in the earlier study. Score hashes cover ordered little-endian float32 outputs. The prior digests summarize lexically sorted arrays of string fields, compact JSON without spaces. The fields are seed, arm, rate, draw and score digest for scores, or clock, arm, rate, draw and mask digest for schedules. Neither digest can prove raw event identity.

For the raw replay use the [same private cache](../README.md) and a separate output directory. Running the parent tests with `ATLAS_UNRAVELED_CACHE` set checks both releases byte for byte.

```powershell
$out = Join-Path $env:TEMP ("tracepoint-atlas-unraveled-" + [guid]::NewGuid())
.venv\Scripts\python.exe -B research/atlas_unraveled/retention/replay.py --directory $cache --out $out
python -B research/atlas_unraveled/retention/verify.py --folder $out
```
