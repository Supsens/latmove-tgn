# AuthChain TGN checkpoint lineage

**We located a difference in initialization and another in frozen-state replay.** The six archived parameter digests still differ from the six [full-development refits](../atlas_novelty/results/stability.csv). Changing initialization alone did not reproduce the original training trajectory. Retain the [archived family analysis](../atlas_families/README.md) and [controlled holdouts](../atlas_novelty/README.md) as separate results.

## How an unused input preserves initial values

Neither fixture has a self-loop before the test period. The [ninth feature](../../src/latmove_tgn/features/causal_features.py) is the self-loop indicator. Its training mean is zero and its [scaling divisor](../../src/latmove_tgn/features/scaling.py) is one. The [TGN](../../src/latmove_tgn/models/tgn.py) also reuses the observed row's features for its sampled negative in standard fitting. With that input always zero, all 32 corresponding [first-layer weights](../../src/latmove_tgn/features/message_encoder.py) have zero gradient under the current objective. Adam here has no weight decay. The controls verify that these weights stay fixed through training.

We used this column as a record of the initializer. For each seed we regenerated the CPU uniform draws in parameter order. Let `r` round to binary32, `u` be a unit draw and `b = r(1/sqrt(input width))`, using width 32 for GRU parameters. We evaluated the same symmetric uniform transform in two ways.

| Calculation | Formula | Comparison |
|---|---|---|
| Round the product first | `r(r(2bu) − b)` | All 17,153 initial parameters match the local PyTorch initializer at each seed |
| Round only the final result | `r((u − 0.5) × 2b)` | All 32 preserved weights match the archived column at each seed on each fixture |

The latter calculation uses binary64 intermediates to represent the exact centered product before the final rounding. The two calculations differ on 13, 17 and 20 of the 32 values at seeds 42, 43 and 44. Their maximum absolute difference is 2.98 × 10⁻⁸. The same seeds repeat across fixtures, leaving **96 distinct positions** for this check. This identifies an arithmetic signature at the recorded seeds. The original processor, compiler, PyTorch build and historical optimizer execution remain unidentified. We cannot recover the trained layers' initial values from the unused column alone. Changing only that unused column could not change the model outputs on these data.

## Checks with existing weights

[Summary](results/summary.csv) compares all six archives. Within each fixture and seed, all four family checkpoint files have identical SHA-256 values. Each archived parameter digest was independently reconstructed from the retained numerical tensors. The current scenario adapter and holdout-study pipeline produced the same ordered events, timestamp batches and full standardized development features. The archived event IDs and scaling agree. The archive does not contain an original feature-matrix digest.

We loaded **only the archived weights** into each newly constructed network and rebuilt memory from empty state through training and validation in order. Host indices, event IDs, last update times and neighbor lists agreed with the saved state. From 118 to 1,162 of 5,280 memory values per model differed, with a maximum absolute difference of 1.32 × 10⁻⁶. This discrepancy occurs without training or changing weights. The experiment cannot isolate which operation first diverged.

## Controls and scope

[CPU controls](results/controls.csv) use seed 42. On v1, one, two and three intra-operation threads gave identical first-epoch loss and parameter digest. With one thread the native first-epoch loss equalled the earlier refit on both fixtures. Using the single-round transform for all parameters missed the archived first epoch on both fixtures. These comparisons cover the named controls only. No model was selected on test outcomes.

The [scenario configuration](../../configs/scenario.yaml), [v2 configuration](../../configs/scenario_v2_final.yaml), [TGN defaults](../../configs/models/tgn.yaml) and [registered factory](../../src/latmove_tgn/models/registry.py) agree with 32 hidden units, 10 epochs after the experiment cap, learning rate 0.01, 10 neighbors and enabled time, edge and memory channels. The versioned checkpoints carry CPU tensor tags. Their payloads omit `negative_count`. The current loader supplies one by default. Original draw logs and per-step training traces are unavailable. File hashes identify the artifacts because the [run ID](../../src/latmove_tgn/evaluation/scenario_benchmark.py) omits software, device and detailed model settings.

## Reproduce

The standard-library verifier uses Python 3.11+, the [numeric evidence](results/evidence.json.gz) and the [prior study ledger](../atlas_novelty/results/ledger.json.gz). It regenerates every initial parameter using the seeded MT19937 sequence, validates all archived parameter fingerprints, checks the input column and ordered IDs, recomputes the frozen memory differences and validation rules, and rebuilds the tables. It does not run training or the neural forward pass. Evidence arrays are base64 little-endian binary32 in JSON. Memory uses ascending host index. [Checksums](results/SHA256SUMS) bind the release.

```sh
python -B -S research/atlas_lineage/verify.py
python -B -S research/atlas_lineage/test_verify.py
```

Full reproduction uses the local project environment, [v1](../../data/scenarios/authchain/authchain.csv) and [v2](../../data/scenarios/authchain-v2/authchain.csv) inputs, their manifests and all checkpoint paths recorded under `stability.archive[].files` in the prior ledger. Examples are [v1 seed 42](../../artifacts/scenario-runs-v1/tgn-s42-holdDCOM-b50000-baaa05c438/checkpoint/tgn.bin) and [v2 seed 42](../../artifacts/scenario-runs-v2/tgn-s42-holdDCOM-b50000-1b63d709bf/checkpoint/tgn.bin). The [probe](probe.py) checks every checkpoint and manifest hash. This run used Windows x86-64, Python 3.11.15, NumPy 2.4.6 and PyTorch 2.11.0+cu128 on CPU. The probe records the build and parallel backend. The verifier tests agreement with this measured environment, so a different floating-point implementation can fail the comparison.

```powershell
$scratch = Join-Path $env:TEMP ("atlas-lineage-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $scratch
$evidence = Join-Path $scratch "evidence.json.gz"
.venv/Scripts/python.exe -B research/atlas_lineage/probe.py --out $evidence
.venv/Scripts/python.exe -B -S research/atlas_lineage/verify.py --evidence $evidence --out (Join-Path $scratch "tables")
```
