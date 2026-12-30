# Tracepoint Atlas · Which part of the ranker earns its review slots?

The full logistic model linked 91 transactions in 240 reviews across the four replication cells. A refit omitting its upstream continuity score linked 92. The two models selected 230 identical pairs and shared 89 exact hits. On the separate confirmation capture, both recovered the same 16 transactions in 60 reviews. This is a retrospective ablation of one composite score. It cannot isolate a temporal graph component inside that score or establish model equivalence.

## Verify the compact package

From this directory, with Python 3.11 or later, run the following command. It requires only `verify.py` and the adjacent `results/` directory.

```powershell
python verify.py
```

The independent standard-library verifier checks all output hashes listed in `summary.json`. It reconstructs 1,920 ordered receipt pairs from the compact records, independently generates all 55,913 laboratory proposals and recomputes the local, timing and gap rankings. It checks all 6,000 block results against the exported review sets, across five methods, two policies and ten budgets. It can validate the exported native and full queues against the receipts. Regenerating their hidden scores and independently verifying the original receipt files require the source workspace. The compact package contains aggregate public RPC results only. Checksums detect changes relative to the included manifest and do not authenticate its publisher.

## Rebuild from source

Use the project environment and run from the repository root. The example writes to a separate directory so the released results remain available for comparison.

```powershell
.venv\Scripts\python.exe research/tracepoint_atlas/build.py --out research/tracepoint_atlas/recheck
.venv\Scripts\python.exe research/tracepoint_atlas/verify.py research/tracepoint_atlas/recheck
.venv\Scripts\python.exe research/tracepoint_atlas/test_atlas.py
```

The default destination is `research/tracepoint_atlas/results`. The builder replaces generated files with the listed names. Use a fresh output directory with `--laboratory-only` to skip the RPC study. The six tests target the released directory and include exhaustive enumeration of 86,400 legal orderings in a tied-score example.

The builder operates offline. It loads both original development captures, the original confirmation, their sealed ledgers under `delivery/observed-edition/evidence`, the published model and training receipt under `artifacts/observed-edition`, and the crossed recording and protocol in `research/journal_replication`. It verifies nested input digests, reconciles each capture using the existing caller-journal verifier, checks disjoint event IDs and validates each sealed queue against reconstructed ranks. It reproduces the seven-feature fit before omitting its first feature. The full run also requires the stored first-MiB prefixes under `research/journal_external`, the original scoring scripts, and archived model weights. It regenerates both passive RPC ledgers, checks their original model seals and verifies the original top-five hit and ambiguity counts. Exact hashes depend on the recorded environment and line endings. A different numerical stack can change the final digits of a refit.

## Outcomes at five reviews per block

Each laboratory row uses 12 blocks and 384 exact references. A review costs one ordered pair. The default policy takes one occurrence per ordered source, relay and destination triple. A hit requires the same two event IDs in the same order as the verified completion journal.

| Laboratory setting | Reviews | Pair logistic | Local logistic | Timing lookup | Native continuity | Shortest gap |
|---|---:|---:|---:|---:|---:|---:|
| Confirmation B, intermediate | 60 | 16 | 16 | 3 | 7 | 0 |
| A, fast | 60 | 27 | 27 | 22 | 13 | 0 |
| B, fast | 60 | 18 | 19 | 25 | 10 | 0 |
| A, slow | 60 | 25 | 24 | 3 | 9 | 0 |
| B, slow | 60 | 21 | 22 | 5 | 8 | 0 |

The four crossed cells share a workstation, services, clock and offered workload seeds within each cycle. Repeated budgets and policy changes reuse the same blocks. The original confirmation remains separate. The replication count sums the last four rows only. Across those 48 blocks the full model gained once, tied 45 times and lost twice against the local refit. Across budgets one through ten its net difference ranged from −3 to +2 hits. All 1,536 transactions were proposed, but only 232 survived selection of one full-model representative per route. Of 149 nonmatching reviews, 56 combined distinct workflows, 65 included one independent call and 28 combined two independent calls. Allowing repeated routes added 20 hits while displacing 15. Distinct reviewed routes summed within blocks fell from 240 to 196.

On the separate public RPC prefixes, known parentage supplies the reference and principal information is unavailable. Among 50 reviews per prefix, shortest gap found 41 and 32 unique links. Native continuity found six and three, timing found 20 and 17, and both logistic models found zero. An ambiguous parent key earns no exact credit. These prefixes come from one production trace. Their RPC links and the laboratory transactions are distinct outcomes. Neither task establishes malicious intent.

## Reproduction details

* **Inventory.** Each successful terminal event admits up to 32 nearest strictly earlier successful arrivals at its source within 24 hours and the same block, requiring three distinct services. Each method uses the same native candidate set. Stable candidate IDs resolve equal scores. All methods sort highest first except shortest gap, which sorts increasing nanoseconds.
* **Fitted controls.** Both logistic fits use 22,669 proposals with 768 verified positives from the two original development captures. Standardization, balanced class weights, L2 regularization with C = 1 and the original L-BFGS settings are shared. The six retained inputs measure known principal agreement, log elapsed time, intervening arrivals and departures at the relay, elapsed time relative to recent relay intervals, and prior departures by that principal from the relay as a fraction of its prior activity. Scores are ranking signals. Class balancing prevents interpreting them as operational probabilities.
* **Timing lookup.** Let n count successful events anywhere in the same block strictly between the two timestamps. Group the development rows by known principal equality and floor(log2(1 + n)). Each score equals (positives + 1)/(rows + 2) in its cell. Empty cells use the overall smoothed development rate, 769/22,671. Missing principals never establish agreement. A coarse bin can tie many candidates.
* **Tie sensitivity.** At five reviews and one per route, process tied score tiers in order, ignoring routes already selected at a higher score. If s slots can be filled at this tier, the minimum is max(0, s − routes with a nonmatch) and the maximum is min(s, routes with a match). Under a uniform permutation of tied occurrences each remaining route is chosen next with probability proportional to its multiplicity. Its expected credit is the exact fraction in that route and tier. The recursion in `ties.py` removes a chosen route, grouping equal multiplicities to compute the expectation. These extrema bound dependence on tie resolution. They have no sampling-interval interpretation. Replication native ranges from 34 to 47 and timing from 0 to 100. The logistic totals are invariant. Public shortest gap ranges from 26 to 50 and 17 to 50, above native even under its favorable ordering.

## Reading the output

| File in `results/` | Contents |
|---|---|
| `curves.csv`, `blocks.csv`, `cycles.csv` | Capture, individual block and replication-cycle counts. `cap=1` selects one pair per route, `cap=0` allows repeats. `k` is the reviews per block. `ceiling` is the number achievable with perfect ordering under the same policy. `represented` counts exact pairs after applying that policy before the review cutoff. |
| `paired.csv` | Paired A minus B differences on the same blocks. Overlap counts common reviews, common hits count exact pairs shared by both, and wins, ties and losses compare hit counts within each block. |
| `ties.csv` | Deterministic counts, attainable score-tie bounds, expected counts under uniform tie permutations and blocks where order can change the count. |
| `transfer.csv`, `transfer_blocks.csv` | RPC totals and block breakdowns. `ambiguous` counts additional reviewed pairs sharing a plausible parent key without a unique match. |
| `local-model.json`, `timing.csv` | Coefficients and development lookup cells. |
| `atlas.json` | The union of every top-ten queue and every reference in each laboratory block. `a` and `b` index its event array. Exact timestamps are decimal nanosecond strings. Each rank array holds the one-per-route rank followed by the unrestricted rank. A null rank means the occurrence lost its route. Event fields `tx`, `request`, `operation`, `step`, `started`, `completed` and `status` come from the journal and are excluded from ranking. |
| `summary.json` | Runtime versions, pinned laboratory input manifests, output SHA-256 digests and primary workload counts. |
