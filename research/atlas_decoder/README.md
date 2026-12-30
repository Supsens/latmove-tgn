# Reconstructing complete sequences on one mixed timeline

**An account-free ranker recovered 15–17 exact paths in 20 reviews per run.** Its results were similar or slightly better without TGN scores. The practical gain here came from searching the full stream and using evidence about where a sequence starts and ends. This [retrospective design](DESIGN.md) tests two simulations with reference labels available during development.

## What entered review

Each simulation has 120 test references. The common queue includes all four withheld scenario names and one copy of every background event. It has 1,003 events in v1 and 1,255 in v2. At seeds 42–44, the TGN flagged at least one event on 47, 56 and 63 references in v1 and 40, 24 and 13 in v2. **No reference had an alert on every step.** Any decoder restricted to alerts therefore had zero exact recall on these mixed timelines.

We instead generated every host-contiguous sequence of two to five attempts, keeping proper subpaths, with distinct hosts and gaps of 1–1,800 seconds. All 120 references entered each inventory of 2,130 and 2,648 candidates. The [table of results](results/summary.csv) gives the full comparisons. Each entry below counts exact ordered matches in 20 reviews. Triples give seeds 42, 43 and 44. A single number denotes a deterministic rule or expectation.

| Ranking | v1 | v2 |
|---|---:|---:|
| Uniform expectation | 1.13 | 0.91 |
| Shortest mean gap | 1 | 2 |
| Maximum TGN risk | 3, 3, 3 | 1, 1, 1 |
| Geometric mean TGN risk | 0, 0, 0 | 0, 0, 1 |
| Matching types, then shortest gap | 2 | 2 |
| Matching types with no same-type extension first, then gap | 15 | 14 |
| Timing, relay competition and boundary extensions | 15 | 12 |
| Linkage, adding type consistency | 16 | 17 |
| **Linkage + TGN** | **15, 15, 15** | **17, 17, 15** |
| Linkage + account consistency | 16 | 17 |
| Linkage + account consistency + TGN | 15, 16, 17 | 18, 17, 14 |

The primary model's yield was 75–85% and its recall was 12.5–14.2%. Across the three fits it recovered 21 and 24 distinct references respectively, including eight in each simulation recovered by all fits. The seeds reuse the same observations. Counting an edge again on every appearance, the primary model recovered 21, 22 and 22 paths in v1 and 21, 21 and 18 in v2 under an alternative limit of 80 edge positions. [Individual queues](results/queues.csv) include both budgets.

**Short, successful paths.** Restricting candidates and references to fully successful two- or three-edge sequences left 39 references among 1,178 candidates and 52 among 1,434. With the original weights, Linkage + TGN recovered 13, 13 and 12 in v1 and 14, 13 and 12 in v2. Linkage alone recovered 12 and 14. The simple rule preferring consistent types and no same-type extension found 12 in each. All used 20 slots.

**Exploratory inspection after scoring.** Shortest gap spent 16 and eight slots on strict contiguous fragments of true sequences. Linkage + TGN spent none. Of its 45 and 49 exact matches in 60 reviews across fits, 33 and 38 had no flagged event. Among the remaining 15 and 11 reviews, 14 and ten respectively linked events within one background scenario. One in each simulation joined events from different scenarios. These [counts](results/diagnostics.csv) describe where the ranking succeeds and which errors remain.

## Training and limitations

Each [archived TGN](../atlas_families/README.md) was fitted before hour 32. We reconstructed its validation scores through hour 41. The sequence classifiers used 60 exact references among 862 and 1,697 validation proposals respectively. We fitted class-balanced ridge logistic models with development-only standardization, fixing all [coefficients](results/coefficients.csv) before the mixed test. The ranker uses the linear predictor, with no probability calibration. Tie order hashes the sequence of passive times, endpoints and sign-in types. The decoder has no direct outcome, path length, literal identity or scenario-name predictor. The upstream TGN does observe sign-in outcomes. The short-path sensitivity also uses outcomes to define eligibility.

The primary model uses mean log gap, mean log count of intervening relay events, log count of valid extensions, adjacent sign-in type agreement, log count of type-consistent extensions, maximum risk and mean log risk. Counts and gaps use log(1 + value). Risk uses a floor of 1e−12. Sign-in type agreement requires both authentication and logon types to match. The two boundary counts include possible predecessors and successors, even at the five-step limit. **Sequence ranking is offline.** A successor can alter the score after the last candidate event. TGN event scoring is chronological and reads only previous seconds.

The two generation settings share the same path law. Every attack preserves sign-in types and an account throughout. All model-visible sign-in type combinations occurred during training, including on background activity. The [exposure audit](../atlas_static/results/exposure.csv) quantifies this overlap. The ratio of tagged to untagged events also rises in the mixed test. Exact recovery here provides no estimate for enterprise incidents.

**Numerical check.** Warm-up reproduced all host clocks, neighbors, observed event IDs and feature scaling. The largest difference from a saved memory entry was 1.32e−6 or less. Two validation boundaries differed by less than 1.8e−7. For v1 seed 42 the saved cutoff admits 47 recomputed validation scores compared with 48 originally recorded. The other five counts agree. The [event table](results/events.csv) preserves both values. Every mixed test starts from the archived state and retains the archived cutoff and tie rule.

## Reproduction and inspection

From the project root, the first command checks the [portable ledger](results/ledger.json.gz) with Python 3.11+ and the standard library. The remaining commands run all tests, including a fresh CPU replay and byte comparison in a temporary directory.

```powershell
python -B research/atlas_decoder/verify.py
$env:ATLAS_DECODER_REPEAT = '1'
.venv/Scripts/python.exe -B research/atlas_decoder/test_decoder.py -v
```

The verifier independently enumerates incoming prefixes, checks development scaling and the first-order equations of all 30 logistic fits, then rebuilds both test rankings and their short-path restrictions. It checks the supplied TGN score ledgers and cutoffs. Recomputing event scores requires the original model checkpoints and the project environment. Use `replay.py --out <fresh-directory>` to retain a second run. Software versions and file hashes are in the [receipt](results/receipt.json).

The [viewer data](results/view.json) use the original whole-file ordinals. For example, `fixtures.v2.runs["42"].references` includes `ssh-p0029`. Its two events scored 0.697 and 0.076 against a 0.685 cutoff. It ranked fourth under `linkage_tgn` and sixth under `linkage`. Each reference includes all ranks, raw inputs and signed contributions to the primary linear predictor. The contributions plus the run intercept equal the reported margin. Use the fixture's `events` and run's `scores` maps to resolve ordinal lists in the review queues. Scores here come from the mixed timeline and can differ from isolated family replays.
