# External transfer after changing LANL training histories

The [local design](design.json) was fixed before the continuous LANL results became available. The original external benchmark results and history diagnostics were already known. The [parity record](parity.json) covers **18 original-fit checks only**. The complete comparison requires the six corresponding intact-history checkpoints and validation rules from a verified [continuous LANL run](../atlas_continuous/PROTOCOL.md). Only a completed run can produce the separate `results` directory.

## Question and comparison

For each target, does training with intact LANL histories change event ranking when both sets of weights see the same external observations and earlier history?

* **Primary.** Within each target and each seed 42–44, compute authentication-only average precision (AP) for the intact fit minus AP for its thin counterpart. Report the sign of each difference, its mean and observed range. AP is mean precision at the end of each tag's complete descending score tier.
* **Secondary.** Repeat the AP contrast for the joint fits. Report each model's ROC AUC (half credit for ties), event recall, F1, alerts, hits, unmatched count, misses and unmatched rate among reference rows. Count tagged and unmatched alerts gained or lost in each pair.

Thin weights come from [the original paired fits](../atlas_joint/README.md). Intact weights come from the continuous LANL run. Both use the same training vocabulary, neural architecture, seeds and supervised training targets. The historical observations available during fitting differ. In this transfer replay both use complete available external histories. Every fit uses **its own census cutoff** from the 47,686,891 preceding LANL validation rows, with continuous histories. Rank 47,686 sets the score boundary. Admit the entire tied group only when it fits. Otherwise exclude it with a strict comparison. Alert differences therefore reflect both the scores and the individually calibrated cutoffs. AP and ROC AUC are threshold independent.

There is no fitting or cutoff optimization on any target. Rank results and workload stay separate by site. Seeds measure variation among three fits on shared observations. There is no pooled test or claim of independent incidents.

## Fixed external queues

| Target | Events | Tags | History | Outcome |
|---|---:|---:|---|---|
| [Synthetic Enterprise](../atlas_public/README.md) | 90,000 | 42,300 | Days 1–15 warm a single clock with 90,000 events. Days 16–30 are scored. | Publisher malicious sign-in |
| [Unraveled](../atlas_unraveled/README.md) | 3,448 | 27 | Twelve cold capture clocks using all 14 authentication text exports. Merge role copies within host. | Lateral Movement stage |
| [RBA](../atlas_public/README.md) | 200,001 | 3 | One cold service clock. Include the full second tied at the 200,000th row. | Account takeover |

The normalized Synthetic Enterprise and RBA inputs, labels and event alignment come from the [archived scorer](../atlas_public/score.py). The full Unraveled parser replaces its earlier ten-file subset and verifies each cached source again. The scorer checks strictly earlier messages, no same-second state access and no warm-up split within a tied second. It retains the latest four incident records per endpoint and the original time and role encoding. Identifiers index history and establish self-loops. Names, identifiers, annotations, proxy labels and retention flags never enter the neural feature tensors. With no aligned external traffic, all four flow fields are zero on current and prior messages, including for joint models.

These simulated or synthesized outcomes differ. Strong associations between current fields and synthetic labels, the three RBA positives and the absence of any eligible Unraveled tag with a verified distinct source address all limit interpretation. The Unraveled exclusions include 45 distinct tagged Windows successes with no usable source. An alert unmatched to a target need not be a benign event. No result establishes generalization to operational incidents or the effect of real target-side flow data.

## Commands

Use the project root and the existing private Unraveled temporary cache. Set `$cache` to the verified `tracepoint-atlas-unraveled-*` directory containing `paths.json` and the fourteen hashed logs. The scripts read local inputs only. They use two CPU threads and do not modify the previous studies.

Once `research/atlas_continuous/results/digests.json` is present, run

```powershell
.venv\Scripts\python.exe -B research/atlas_new_transfer/score.py --cache $cache
python -B research/atlas_new_transfer/verify.py --continuous research/atlas_continuous/results
```

The scorer invokes the continuous study's own verifier, checks the original model artifacts and external inputs, loads the six new state dictionaries, and selects exactly one `census` threshold per fit from `rank_ledger.json.gz`. It rejects pilot results and requires a fresh output directory. Use `--continuous PATH` to select a different complete source and `--out PATH` for a new output directory. Use `--folder PATH` to check that directory with the verifier.

To check the earlier fits alone or run fixtures, use

```powershell
.venv\Scripts\python.exe -B research/atlas_new_transfer/score.py --cache $cache --parity
python -B research/atlas_new_transfer/verify.py --parity
$env:ATLAS_UNRAVELED_CACHE = $cache
.venv\Scripts\python.exe -B research/atlas_new_transfer/test_transfer.py -v
```

The dry run uses original LANL thresholds solely to reproduce earlier decisions. It requires exact rank-label, tie-ending and decision bitmaps on Synthetic Enterprise and RBA, plus exact agreement on all six-score tuples, cohort and endpoint categories, labels and multiplicities in the full Unraveled ledger. It also checks the metric calculations against a second implementation. A repeated dry run verifies the existing record without replacing it. The standalone `--parity` verifier checks the pinned dry receipt and its structure. The tests cover calibration tie handling, threshold and paired-count inconsistencies, bit packing, randomized score ties, clock boundaries and field isolation. The cache variable enables a complete original-fit replay.

## Evidence after the full run

* `runs.csv` contains the 36 site-by-fit metrics and the applied cutoff and operator. `paired.csv` contains the 18 paired differences and gained and lost alerts. `summary.json` groups three-seed means and AP contrast ranges by site and input set.
* `ledger.json.gz` contains only packed labels in descending score order, tie endings, alert bits, counts above and at threshold, ordered float32 score digests and eight-cell paired tables indexed by tag, thin alert and intact alert. No raw scores, timestamps, users, hosts or original chronological rows are released. Digest input is little-endian float32 in the fixed target order.
* `receipt.json` links model digests, source inventory digest, census tie counts and cutoffs, software versions and evidence hashes. The [standard-library verifier](verify.py) recalculates all metrics, tie boundaries, paired margins and summaries. It reconstructs the old thin decision bitmap at the old alert count and requires its full rank digest and score digest to match the dry run. Without `--continuous`, this arithmetic check uses only the transfer folder. Supplying `--continuous` also reconciles threshold provenance and new weights against the source ledger and release.

The compact evidence supports arithmetic checks, including calibration counts and complete ties. Rebuilding histories, validating joins and regenerating predictions require the original local inputs and pinned numerical environment.
