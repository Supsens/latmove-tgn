# Does retaining every tag in history consistently raise average precision?

**The direction varied.** On Synthetic Enterprise, two of three frozen fits ranked tags worse under tag-dependent retention than under a random sample of the same size. The third fit ranked them better. On Unraveled, tag-dependent retention gave lower average precision (AP) in 46 of 48 comparisons across the two rates. On RBA it gave higher AP in 43 of 48, with much of the difference concentrated in one repeated source. No Unraveled or RBA tag crossed its fit's frozen cutoff in any condition.

This retrospective sensitivity analysis extends the [LANL history study](../atlas_stream/README.md) using the [public transfer inputs](../atlas_public/README.md). Here **every test sign-in remains a scoring target** in every condition. Sampling changes only which records can become messages for subsequent sign-ins. In particular, the class fraction in the scoring queue stays fixed. The exercise tests sensitivity to missing history. It cannot establish the prevalence of these sampling schemes or the recovery of incidents, paths or verified remote transitions.

## Results on each fixed queue

Full uses all available earlier sign-ins within each clock. Tagged retains all tagged test rows plus a random sample of the others. Matched draws the same total number uniformly within each clock. Uniform samples the indicated percentage of all test rows regardless of tags. Writes count selected test rows, including any at the end of the clock that cannot affect a later score. Warm-up is separate.

| Source | Rate | Tagged and matched writes | Full AP | Tagged AP | Matched AP | Uniform AP | Tagged above matched |
|---|---:|---:|---:|---:|---:|---:|---:|
| Synthetic Enterprise | 1% | 42,777 | 0.545157433 | 0.542400433 | 0.545842045 | 0.543904636 | 8/24 |
| Synthetic Enterprise | 10% | 47,070 | 0.545157433 | 0.540415932 | 0.546246689 | 0.545663679 | 8/24 |
| Unraveled | 1% | 46 | 0.007327657 | 0.008099288 | 0.011653440 | 0.015464920 | 0/24 |
| Unraveled | 10% | 224 | 0.007327657 | 0.007304491 | 0.010556898 | 0.010801075 | 2/24 |
| RBA | 1% | 2,003 | 0.000151671 | 0.000907871 | 0.000052288 | 0.000052176 | 21/24 |
| RBA | 10% | 20,003 | 0.000151671 | 0.000782048 | 0.000104122 | 0.000104116 | 22/24 |

Each AP is the mean of complete, separately ranked queues. Full has three training seeds. Each sampled arm crosses those fits with eight random draws. The 24 paired differences at a rate reuse the same data and fits. Draws measure mask variability, and the three seeds measure fit variability. Counts and observed ranges are descriptive. The outcomes differ across sources and must be kept separate.

### Score shifts and workload

The table compares each 1% condition with full history on the same rows. An exact change can be tiny. The 0.01 cutoff on absolute score change gives a second descriptive scale. Scores are uncalibrated. The fixed LANL decision thresholds remain unchanged.

| Source | History | Scores changed | Absolute change ≥ 0.01 | Mean alerts | Mean tagged alerts |
|---|---|---:|---:|---:|---:|
| Synthetic Enterprise | Tagged | 95.861% | 5.408% | 5.875 | 2.625 |
| Synthetic Enterprise | Matched | 96.953% | 1.258% | 0.625 | 0.250 |
| Unraveled | Tagged | 98.845% | 52.077% | 5.000 | 0 |
| Unraveled | Matched | 99.498% | 50.404% | 11.375 | 0 |
| RBA | Tagged | 99.999% | 9.551% | 0 | 0 |
| RBA | Matched | 99.999% | 9.530% | 0 | 0 |

The full-history means were 1, 252.33 and 0 alerts respectively, with zero tagged alerts. The [run table](results/runs.csv) supplies both rates, including gained and lost decisions and the directions of tagged score changes. See the [summary](results/summary.json) for means, AP ranges and paired differences.

## What the targets capture

* **[Synthetic Enterprise](https://www.kaggle.com/datasets/codewithdaniel1/synthetic-enterprise-auth-logs)** supplies simulated malicious sign-ins. All 90,000 rows from days 1–15 warm history in every write schedule. Days 16–30 have 42,300 tags among 90,000 rows, including 8,883 tagged self-loops. Retaining every tag plus 1% of other rows therefore writes **47.53%** of the test stream. Compared with matched sampling, tagged AP fell in every draw for fits 42 and 43 and rose in every draw for fit 44, at both rates.
* **[Unraveled](https://gitlab.com/asu22/unraveled)** supplies a semi-synthetic subset of ten of fourteen source files. Nine capture clocks start empty and remain separate. The same 1,992 test events form the ranked queue. Its 27 tags mean the Lateral Movement stage. Other stages can contain malicious activity. Four tags refer to local records and 23 have unresolved hostname and address provenance. The [original mapping](../atlas_public/README.md) establishes no independently confirmed remote transition for these tags.
* **[RBA](https://github.com/das-group/rba-dataset/releases/tag/v1.0.0)** supplies synthesized sign-ins to one logical service. History starts empty. The first 200,000 rows and the final tied second give 200,001 events. Three rows have account takeover tags. The attack-IP proxy is excluded. The second tag has one earlier source message in full history, the first tag 55 seconds before it. The other two tags have empty source histories. A shared anonymous source token cannot establish a shared person or incident.

Two exploratory checks help explain why the magnitude can mislead.

1. **Current observations alone.** Disabling both endpoint pools in the frozen fits gave mean AP 0.838229294 on Synthetic Enterprise, 0.013367619 on Unraveled and 0.000030775 on RBA. All 25,378 synthetic RemoteInteractive sign-ins are tagged. One pattern alone, successful NTLM RemoteInteractive with distinct endpoints, accounts for 19,621 tags and zero other rows. This pattern is in the second or third score tier with history disabled. The [current-field table](results/patterns.csv) groups by passive categories and the exact descending score tier in each disabled fit. Floating-point output can split an identical pattern into multiple tiers. The observed splits contain no tags. This control uses the original weights without a refit.
2. **RBA deletion.** Removing only the second tag from the scored queue while keeping every other score and history fixed reduced 10% tagged AP from 0.000782048 to 0.000048219. Matched AP changed from 0.000104122 to 0.000038382. At 1%, deleting it gave 0.000131461 and 0.000044782 respectively. These queues have just two remaining positives. The [three-tag ledger](results/rba_tags.csv) records each tag's inclusive rank interval and any prior source tag. The verifier reports all three deletions on request.

## Design and controls

1. Load the authentication-only [LANL checkpoints](../atlas_joint/results/receipt.json) at seeds 42–44. Check the original vocabulary and inclusive thresholds against the pinned artifacts and the 100th largest of 100,052 validation scores. No fitting, recalibration or model selection uses the external data. The same passive observations and four zero flow fields enter every fit.
2. Fix each archived clock's length N and tag count P as aggregate design constants. Round quotas to the nearest integer with halves up. For rate r, the tagged schedule writes P plus round(r × (N − P)) rows. Shuffle the N − P non-tag ordinals and consume one selection bit per non-tag in arrival order. Match the volume by sampling that many positions uniformly from all N positions. The separate uniform arm samples round(r × N). The 1% and 10% rates span a tenfold difference in background retention. They are illustrative choices.
3. Generate schedules without replacement using Python's seeded shuffle. The seed string is `atlas-external-history/{site}/{zero-based clock}/{draw}/{domain}` with draws 1–8. The two blind schedules share the `all` permutation. The tagged schedule uses `others` when P is positive and the same `all` permutation otherwise. The lower rate nests within the higher one. Fits share schedules. Matching conditions on a retrospective total. It neither requires future tag locations nor copies the timing of tagged writes into the blind schedule. The uniform arm also avoids conditioning its quota on P. These controls match overall volume only where specified. Endpoint occupancy, timing and earlier message identities can all change.
4. Score all events with the latest four retained incident sign-ins per endpoint strictly before their timestamp. Within an earlier tied second the cap orders messages by encoded content and endpoint role. The index excludes every same-second record, checks every occupied slot against its write mask and reuses the original continuous age encoding. Only the tagged write selector reads row labels before evaluation. No label, retention rate or schedule bit is a model feature. Access to annotations makes the tagged intervention retrospective.
5. Compare full-history indices and roles with the original encoder, then require bitwise score agreement with a fresh run of the [unmodified scorer](../atlas_public/score.py). The public archive stores rank, tie and decision bitmaps. All nine full-history runs match them exactly. Repeat every forward pass with graph context disabled and require identical scores across all schedules for each fit and clock.
6. Compute AP as the mean over tags of precision at the end of their complete score tier. The [compact ledger](results/ledger.json.gz) carries chronological tag bits for the [schedule audit](results/schedule.csv), three rank bitmaps per run and a paired count table. Its axes in order are reference bit, full decision, new decision and shift bin. The five bins are unchanged, drop under 0.01, drop of at least 0.01, rise under 0.01 and rise of at least 0.01. Mask hashes cover most-significant-bit-first packed writes with zero padding. Score hashes cover ordered little-endian float32 values.

## Reproduction

From this directory, Python 3.11 or newer can check the release with the standard library.

```powershell
python -B verify.py --show-rba
```

This checks [file hashes](results/receipt.json), recomputes all 528 test write schedules and all 450 run metrics, compares full rank bitmaps with archived digests, checks paired shifts, verifies disabled digest equality and reconciles both diagnostic tables with the score tiers. The compact files cannot regenerate scores, prove source identities or validate the endpoint joins. The complete replay requires the local normalized inputs listed in the receipt, including files beneath `.build`. It reuses the existing normalization and does not download or reparse publisher archives.

From the original project root, use the pinned Python environment for scoring. The last command repeats the entire analysis in a temporary directory and compares every output byte with the release. Runtime and numerical library differences may affect exact hashes.

```powershell
.venv\Scripts\python.exe -B research/atlas_external_history/replay.py --out research/atlas_external_history/recheck
python -B research/atlas_external_history/verify.py --inputs --folder research/atlas_external_history/recheck
$env:ATLAS_EXTERNAL_HISTORY_REPEAT = '1'
.venv\Scripts\python.exe -B research/atlas_external_history/test_history.py -v
```
