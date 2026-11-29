# Reproduce the prefix-budget experiment

Run the following from the project root in the study environment. The program writes a new table and provenance receipt into the specified directory. It regenerates nine simulator CSVs in temporary storage, restores and checks the existing event models and both path heads, and scores each draw on CPU.

```powershell
.venv/Scripts/python -m scripts.review_prefix_replication --out .build/review-prefix-repeat
Get-FileHash .build/review-prefix-repeat/prefix_budgets.csv -Algorithm SHA256
.venv/Scripts/python -m pytest -q tests/test_review_prefix_replication.py
```

The published CSV SHA-256 is `82f9660ddd02fd4d1781f593330654957dc138e0638407847f94ac22cd85a0f6`. The JSON receipt gives fixture hashes, candidate score vector hashes in baseline/augmented order, top-five and top-fifty prediction-and-queue hashes, component digests, source file hashes and library versions. The top-fifty list fixes every smaller workload. A rerun can compare these fields to locate differences before comparing hits.

## Design and measurement

The design in `docs/superpowers/plans/2026-11-28-tracepoint-review-edition.md` specifies seed 2027 as a separately reported historical anchor and seeds 2028 through 2035 as eight replication draws. Each draw uses AuthChain v2 settings with 6,000 background events, a background chain fraction of 0.40, 30 scenarios per technique, and the same two-day end time. Only observations at or after second 147,600 enter the scorer, with fresh history. They fall in the final seven hours of one aligned eight-hour shift. The literal site namespace stays fixed at `authchain-v2`, preserving the candidate-ID and score-tie rules across runs.

The two archived heads were fitted on seed 2026. The baseline uses the gap, two historical directed-pair rarity scores and two frozen event-history probabilities. The augmented head adds two frozen temporal graph probabilities. All parameters, eligibility, beam width (32), candidate construction and deterministic tie ordering come from the archived prefix protocol. Family exclusions apply to path-head training labels only. The simulator and pretrained event encoders are shared across draws.

Each arm scores the same two-event proposals using seven telemetry channels. Within each shift it keeps the highest-ranked instance per ordered host route. Ties use candidate identity. Rankings and score hashes are computed before the separate reference-bearing read. This separation takes place inside one local process. A hit requires both original event IDs, in order, from the start of a fully successful reference incident. Deduplication can discard the exact instance even if it has the same hosts as a retained route. Candidate average precision (AP) is computed over all proposals before route deduplication.

Each CSV row identifies one seed, arm and per-shift budget. `reviewed` counts distinct inspected routes and `hits` counts distinct matched reference prefixes. `references` counts eligible incidents, `available` counts their exact prefixes among the proposals, and `ranked_routes` counts deduplicated routes. Candidate AP repeats across budgets as the score vectors are identical. The primary contrast is augmented minus baseline hits at budget five within each replication seed. Larger budgets describe workload sensitivity. The same references recur across budgets and arms. Seed-level variation describes this generator and fixed models. Public field recall and complete-path recovery require separate evidence.

## Secondary paired-identity diagnostic

After inspecting the primary results, we compared the identities of the exact prefixes recovered by the two heads. The registered plan and the primary table are unchanged. The post hoc table `paired_prefix_diagnostics.csv` has SHA-256 `3c743c53e1b01cfb9382b2972bfb736e55f5fc696aeddfa281dbe9ef4b55a5e7`. For each seed and cap, the common, tree-only, graph-only and neither counts partition the reference set. Each arm also reports exact representatives retained after route deduplication, available references lost at deduplication and retained references below the review budget. Both conditions compare ordered event IDs within the same seed. An incident absent from the candidate inventory would count in references minus available. The historical anchor remains separate.

To export the synthetic candidate score vectors and exact references for independent re-ranking, add `--audit-inputs NEW_DIRECTORY` to the rebuild command. The destination must be new to prevent mixing runs. Each score file records candidate identity, hashed ordered host route, shift start, event ID pair and both floating-point scores before the reference read. Each separate reference file records ordered event ID pairs. Sort candidates by descending score then ascending candidate ID, retain the first per shift and route, and select the first K per shift. Match the resulting event ID pairs against that seed's reference file.
