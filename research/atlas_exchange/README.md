# Does an exact sequence identify which workflow merits review?

**The same ranked list can have high structural accuracy and very low credit under an independent review label.** In a hypothetical control, we keep every event, score and proposal. In each of four families we designate one of 30 references uniformly for credit and regard the remaining 116 workflows as permitted lookalikes. This is an imposed label law. It supplies no evidence that the simulator's real reference labels, or labels in enterprise data, follow that law.

The [local protocol](PROTOCOL.md) was hashed after seeing the earlier full and sparse results, before computing this comparison. The [earlier replication](../atlas_replication/README.md) provides 50 fixed suffixes for each configuration and three model seeds per suffix. Its boundary audit addressed background sequences split at hour 41. Here the primary outcome is exact ordered matches among 20 reviews.

## Identical logs and rankings

The full column credits all 120 original references. The next three columns average over all 810,000 possible assignments of four targets. The realized column uses the exact four references kept in that suffix's paired sparse stream. No observations are removed in this table.

| Configuration | Ranker | Full | Expected hits | Expected recall | P(zero) | Realized hits |
|---|---|---:|---:|---:|---:|---:|
| v1 | Linkage + TGN | 16.893 | 0.563 | 14.08% | 54.16% | 0.640 |
| v1 | Linkage | 16.520 | 0.551 | 13.77% | 54.95% | 0.720 |
| v2 | Linkage + TGN | 14.807 | 0.494 | 12.34% | 58.74% | 0.453 |
| v2 | Linkage | 13.720 | 0.457 | 11.43% | 61.28% | 0.380 |

For a fixed review prefix, let cᵢ be its number of exact references from family i. One independent hidden assignment per family makes each family's hit probability cᵢ/30. Multiply the four factors ((30 − cᵢ) + cᵢz) and divide by 30⁴. The coefficient of zᵏ is the probability of k credited hits. Thus expected hits equal full hits divided by 30, and **expected recall equals full structural recall**. Expected precision for Linkage + TGN falls from 84.47% to 2.82% in v1 and from 74.03% to 2.47% in v2.

The [assignment table](results/assignment.csv) averages those distributions over a uniformly chosen suffix and fit. The 150 fit–suffix combinations per configuration share 50 assignments. Linkage + TGN returned zero in 78 and 89 of those 150 runs in v1 and v2. Its realized results reflect the public, reproducible selection schedule. A rule that could read that schedule or obtain assignment feedback would be outside this control.

## Tight bounds for a reviewer blind to the assignment

Even knowing every sequence boundary and family, a fixed reviewer can cover at most 20 distinct references in 20 proposals. Each has probability 1/30 of credit, so expected hits are at most **2/3**, expected recall at most **1/6**, and the chance of any hit at most **2/3** by the union bound. Choosing 20 distinct references from one family attains all three bounds. Independent randomization averages over fixed queues and preserves them. A finite realized mean can exceed a bound on expectation, as in v1 Linkage.

At 80 event reads, repeated appearances cost again. For each family and count, taking its shortest references minimizes cost. Over feasible count vectors, maximize total covered references for expected hits and separately minimize the product of family miss counts for the any-hit bound. The average optimal expectations are 1.213 and 1.209, and the average optimal any-hit probabilities are 86.26% and 86.74%. The [bounds table](results/bounds.csv) includes a feasible family-count witness for each objective and suffix. Witnesses use alphabetical family order. Linkage + TGN reached expected counts of 0.744 and 0.639 at that budget.

## Keeping the same four targets while changing the observed stream

Each stage starts with the preceding stage's data. Filtering removes every proposal that uses a deleted observation and refills the same budget in the original rank order. Refreshing linkage recomputes sequence features while retaining the earlier full-stream event risks. The final column uses the archived sparse replay, including updated temporal risks.

| Configuration | Ranker | Credit only | Filter proposals | Refresh linkage | Sparse replay |
|---|---|---:|---:|---:|---:|
| v1 | Linkage + TGN | 0.640 | 3.047 | 3.487 | 3.493 |
| v1 | Linkage | 0.720 | 2.860 | 3.400 | 3.400 |
| v2 | Linkage + TGN | 0.453 | 2.067 | 2.167 | 2.027 |
| v2 | Linkage | 0.380 | 1.940 | 1.940 | 1.940 |

In this order, filtering alone accounts for most of the observed increase. It removes competition using simulator membership and therefore reveals information about the assignment. The earlier ceilings no longer apply. The [stage table](results/stages.csv) gives both budgets, costs, recall and zero counts. The decomposition depends on the order of interventions. It cannot establish a general effect of prevalence, model quality or workflow intent.

## Reproduction

All scripts use Python 3.11+ and the standard library. Run from the project root. The verifier uses this directory plus the sibling replication's `generation.py`, `verify.py`, `results/receipt.json` and `results/ledger.json.gz`. Production and tests additionally require `atlas_decoder/decoder.py` and the replication's `results/fits.csv`.

```powershell
python -B research/atlas_exchange/verify.py
python -B research/atlas_exchange/test_exchange.py -v
python -B research/atlas_exchange/analyze.py --out research/atlas_exchange/repeat
python -B research/atlas_exchange/verify.py --folder research/atlas_exchange/repeat
```

The [compressed fit table](results/fits.csv.gz) gives the four family counts, credited indicators, all five integer assignment frequencies, and exact hits and costs for every stage. The verifier rebuilds queues using a separate implementation, checks the original order digests, sums disjoint family-hit patterns and independently searches the feasible cost vectors. Four tests include exhaustive assignment and review-subset enumeration on small examples. No model is refitted and no additional timelines are drawn.
