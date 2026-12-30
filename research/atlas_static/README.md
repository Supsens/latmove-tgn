# How training negatives affect the static graph baseline

The archived GraphSAGE control chose only seven distinct negative destinations in each AuthChain simulation. One host supplied 1,823 of 3,103 training negatives in v1 and 2,374 of 4,461 in v2. Another 5 and 73 negative rows respectively reversed observed training edges. GraphSAGE scores both directions identically. We revisited the same simulations after observing these properties.

## Paired refits

Each observed training row contributes one artificial link with its source fixed. The original rule takes the **first** eligible destination in sorted host order. **Uniform** instead samples from eligible destinations with replacement using Python's Random seeded at the fit seed. The sample stays fixed for ten epochs. **Directed** excludes self-loops and observed forward edges. **Symmetric** also excludes observed reverse edges. All eligibility checks use training data alone. Uniform sampling is conditional on the source.

The [existing evaluation](../atlas_families/README.md) supplies identical train, validation and test rows, model initialization per seed, optimizer and path decoder. We reselect each validation cutoff at 5% of rows, excluding an entire boundary tie if needed. In v2, uniform directed seed 44 and uniform symmetric seed 42 each admit 65 of 66 allowed alerts. The remaining fits use all validation slots. Each fit scores four family slices sharing the same background.

| Set | Destination | Exclusions | F1 | FPR | Detected | Touched | Exact |
|---|---|---|---:|---:|---:|---:|---:|
| v1 | First | Directed | .0427 | .0742 | 21 | 19 | 3 |
| v1 | First | Symmetric | .0427 | .0742 | 21 | 19 | 3 |
| v1 | Uniform | Directed | .0978 | .0413 | 69 | 12 | 1 |
| v1 | Uniform | Symmetric | .0853 | .0383 | 60 | 9 | 0 |
| v2 | First | Directed | .0428 | .0732 | 28 | 16 | 0 |
| v2 | First | Symmetric | .0448 | .0728 | 30 | 16 | 0 |
| v2 | Uniform | Directed | .0819 | .0500 | 62 | 13 | 1 |
| v2 | Uniform | Symmetric | .0910 | .0488 | 66 | 16 | 1 |

Event rates pool the scored rows. The last three columns count reference replays out of 360 per row, covering 120 distinct paths at seeds 42–44. Detection requires one true alert, touch requires a true event in a returned path, and exact recovery requires the complete ordered event sequence. Uniform sampling improved event F1 in both simulations under both exclusion rules. Exact matches remained rare. The three original v1 matches repeat the same reference. Changing eligibility also changes the realized uniform draws. These comparisons describe the two simulations and share the original test records.

## What was held out

The [generator](../../src/latmove_tgn/datasets/authchain.py) draws path lengths, endpoints, gaps and outcomes by the same rules for every attack name. All 165 hosts appeared in training. Every test attack used an authentication/logon-type pair seen in training. A training **attack** shared that pair for 336 of 446 test attack rows in v1 and 301 of 408 in v2. DCOM and WMI share WinRM's pair. PassTheHash shares the SMB and PsExec pair. SSH's pair appeared on 392 and 587 background training rows. The holdout tests later scenarios with new names under the same generation process.

The chain parameter f determines the number of calls to the background chain generator, floor(N × f / 3). Each call generates one to three rows. At f = .25 and .40 the generators emitted 665 and 1,553 rows respectively. Only 551 of 4,000 and 1,260 of 6,000 background rows belonged to multi-event chains.

## Reproduction

Run these from the project root. The first command uses only Python 3.11+ and the bundled [results](results/). The second uses the project environment and a fresh output directory.

```powershell
python -B research/atlas_static/verify.py
.venv/Scripts/python.exe -B research/atlas_static/replay.py --out research/atlas_static/recheck
```

The verifier checks both simulated CSV digests, reconstructs generator counts and exposure, recomputes the negative-pair sequence digests and validation rules, decodes test scores and rebuilds all six CSVs. The [ledger](results/ledger.json.gz) includes the simulated observations and scores. Only the full replay regenerates both inputs and refits all 24 models. It also requires exact agreement with every archived GraphSAGE test score, validation rule and predicted path. Local software versions and source digests appear in the [receipt](results/receipt.json).
