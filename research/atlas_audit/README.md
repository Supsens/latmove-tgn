# Independent audit of continuous scoring

This local audit uses the archived enriched partitions and the existing engineering prefix. The full population and the two raw publisher archives were unavailable at audit time. No full-census outcome is inferred from the pilot.

## Findings

* The independent chronological implementation in [check_history.py](check_history.py) matched the four stored IDs and roles at both endpoints for all 432,196 pilot queries and all 450,700 enriched queries. It matched all four directed traffic features in the pilot and all 432 archived queries in that prefix. The independent sweep admits completions at the lower 1,800-second boundary and excludes the current second.
* The factorial and equal-volume write encoders both agreed with the independent history on every query, using 90,622 randomly retained pilot writes and 94,492 enriched writes. Only strictly earlier events entered a query. The three archived factorial controls changed no alert decision. Maximum score differences were 2.38e−7, 1.79e−7 and 1.79e−7. The largest difference in noninterpolated average precision was 2.22e−16.
* Running the original retained stream through the new training code reproduced every loss and parameter tensor of all six archived neural fits. The equal-volume write encoder reproduced every validation and test score, 350,102 per authentication seed, when given the earlier retained schedule. These checks use the enriched histories only.
* The four studies' 20 existing tests passed, including independent hypergeometric checks, time ties, strict versus inclusive validation rules, AP on the 250,050 test queries and removal of whole days from the ranking population. The source and current-signature controls describe training-tag regularities. Outcome-dependent retention remains a retrospective selection policy.
* The first ingestion review found divergent handling of whitespace, nonnumeric protocols and negative flow counts. The revised reader passed the relevant constructed cases. The pilot predates those changes. It cannot establish the prevalence of input anomalies. The full run still has to verify the raw digests, chronology, population, annotation mapping and agreement with the prepared sample.

## Why final tie order matters

Within one host and earlier second, the authentication key sorts categories, failure, loop and role. Those fields do not fully specify traffic features. Reversing only the final tie order changed which traffic features were retained on 94 enriched queries, including 31 training, 33 validation and 30 test queries. The pilot yielded 49,353 changed message multisets across 432,196 queries. Among the 432 retained pilot queries, 59 changed. The largest joint-score difference across the three thin fits was 0.10533. Changing the inference batch layout alone yielded at most 2.61e−8. These pilot results concern an early training prefix without test tags.

The [follow-up design](TIE_DESIGN.md) freezes all original validation cutoffs and compares six joint models on the sampled test queries with complete history. For each endpoint the script compares four exact message records, each with 33 float32 fields including role and age. Sorting those records distinguishes a changed multiset from a permutation. The score calculation keeps paired queries in identical inference slots.

Before testing, the script reconstructs both terminal histories at day 20. For each host it retains every observation at or after the oldest cached timestamp, including that entire tied second. Any excluded observation has four strictly later competitors at each endpoint. The forward state must exactly reproduce the stored IDs, times, roles, ordering keys and features. Both terminal states matched unpruned replays on the pilot. Test days then use every observation.

## Commands

Run from the project root. The prefix path should contain the original pilot inventories, shards and benchmark predictions.

```powershell
$pilot = "$env:TEMP/tracepoint-atlas-data-20261212/pilot-a"
.venv/Scripts/python.exe -B research/atlas_audit/check_history.py --pilot $pilot
.venv/Scripts/python.exe -B research/atlas_audit/ties.py --pilot $pilot
.venv/Scripts/python.exe -B research/atlas_audit/test_audit.py -v
```

The four additional audit tests cover split tied seconds and cross-window warm-up, exact message multisets, both threshold semantics and a 250,050-query arithmetic check. Synthetic score perturbations in the last test exercise the production ledger format in memory. The three retained-stream controls can be repeated independently.

```powershell
.venv/Scripts/python.exe -B research/atlas_factorial/score.py --parity
.venv/Scripts/python.exe -B research/atlas_writes/study.py check
.venv/Scripts/python.exe -B research/atlas_continuous/parity.py
```

After producing the continuous study's full report, use its scratch directory as `$scratch`. Keep both shard inventories, all shards, the end-of-day-20 state, the completion record and day 21–29 score arrays. The scorer checks study and code digests and writes a fresh `research/atlas_audit/results` folder. The second command uses only Python 3.11+ and the standard library.

```powershell
.venv/Scripts/python.exe -B research/atlas_audit/ties.py $scratch
python -B research/atlas_audit/check_ties.py
```

The portable ledger stores delta-coded sampled IDs, a per-query exposure mask, daily census counts and exact score bytes. Paired float32 bit patterns are stored by XOR from the preceding vector. The verifier checks sampled IDs and tag IDs against separate fixed digests and reconstructs the original daily tie counts, ranks and decisions against the continuous ledger. It then recomputes both APs, score differences and decision flips at every fixed cutoff. In `summary.json`, `layout` compares the matched-batch forward run with the original published-order scores. `paired` compares reversed against forward in identical batches. The portable check validates the recorded exposure counts. Recomputing the histories requires the raw working data.
