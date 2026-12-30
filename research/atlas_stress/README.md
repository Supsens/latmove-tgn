# How much does recovery depend on one account per path?

In both [AuthChain simulations](../atlas_families/README.md), all 120 reference paths keep a single source account. The 12 accounts on these paths never occur among the 80 background accounts. We changed only the account aliases used to assemble paths from frozen test events. This exploratory test measures the linker's dependence on those assumptions. The TGN scores, hosts, times, event IDs and reference sequences stay fixed.

**Sharing background accounts had little effect. Changing accounts within a path did.** With strict equality and shortest mean gap, sharing alone moved exact hits from 12 to 12 in v1 and from 8 to 7.97 in v2. When half the paths changed accounts, those means fell to 5.72 and 4.22.

## Twenty reviews per simulation

Each row sums four separate five-path queues. Each family contributes 30 distinct reference paths. We average over 32 paired alias assignments for the altered conditions and over three repeat fits for TGN. Original rows use the unchanged assignment. The final four columns give mean exact hits in 20 reviews. The candidate column counts **all** paths left after pruning, including background paths.

| Simulation | Accounts | Rule | References generated / 120 | References retained | Candidates | Gap | TGN peak | TGN geometric | Uniform |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| v1 | Any | Hosts only | 120 | 110 | 618 | 10.00 | 5.00 | 3.00 | 3.60 |
| v1 | Original | Equal | 120 | 119 | 240 | 12.00 | 10.67 | 3.00 | 9.92 |
| v1 | Shared | Equal | 120 | 118.94 | 241.75 | 12.00 | 10.61 | 3.01 | 9.84 |
| v1 | Half switch | Equal | 60 | 59.69 | 229.81 | 5.72 | 6.35 | 1.70 | 5.20 |
| v1 | Half switch | At most one change | 120 | 114.47 | 565.94 | 10.59 | 5.84 | 2.88 | 4.05 |
| v2 | Any | Hosts only | 120 | 107 | 1,044 | 4.00 | 1.67 | 2.33 | 2.07 |
| v2 | Original | Equal | 120 | 119 | 362 | 8.00 | 6.67 | 1.67 | 6.57 |
| v2 | Shared | Equal | 120 | 118.81 | 365.03 | 7.97 | 6.57 | 1.69 | 6.51 |
| v2 | Half switch | Equal | 60 | 59.56 | 342.03 | 4.22 | 3.78 | 1.00 | 3.48 |
| v2 | Half switch | At most one change | 120 | 112.94 | 911.00 | 3.00 | 2.28 | 2.31 | 2.49 |

Allowing one change made every reference eligible before pruning. More paths then competed for the same slots. With shortest-gap ranking in v2, the relaxed rule kept 1.625 previously exact hits, lost 2.594 and gained 1.375 switched paths. In v1, it lost 1.375 and gained 5.75 switched and 0.50 unchanged paths. The [paired counts](results/paired.csv) compare the same ordered reference IDs within each assignment, family and fit. Losses can occur at pruning or ranking.

The all-switch boundary check illustrates a metric difference. Equality excluded every complete reference by construction. Shortest-gap review still found a correct adjacent event pair on 11 paths in v1 and 6.875 in v2 on average. Partial overlap can remain high even when exact recovery is impossible.

## Protocol

1. **Assign aliases.** For each simulation and draw numbered 1–32, sort the background aliases by SHA-256 of `atlas|{fixture}|{draw}|{alias}`. Map the 12 positive aliases in lexical order to the first 12. This preserves equality among positive events while sharing all their accounts with the background. Use the next 12 for the replacement map. For `half`, sort the 30 reference labels in each family by the same hash with `{family}|{pathId}` in the alias slot. Replace the alias from edge two onward for the first 15 paths. For `all`, apply the same switch to all 30. The background stays fixed. Labels define the intervention and evaluation only.
2. **Assemble.** Use all events in each held-out slice, including failed attempts. Link directed host paths of two to five edges with strictly increasing times, gaps up to 1,800 seconds and no repeated host. This host inventory is fixed across assignments. Keep paths with zero principal changes (`equal`), at most one (`one`), or any number (`host`, reported once). Remove proper contiguous subpaths **after** applying each rule. The one-change allowance matches the constructed perturbation and uses no fitted parameters.
3. **Rank.** Every policy sees the same maximal paths within a rule and assignment. Review five by ascending mean time gap, descending maximum TGN score, or descending geometric mean TGN score floored per edge at 10⁻¹². Break ties by SHA-256 of the ordered event IDs joined with `|`. Uniform draws five without replacement from each queue of size N. Expected exact hits equal five times the fraction of exact candidates. For each reference with m candidates containing an adjacent pair, the chance of at least one such review is `1 − C(N−m,5) / C(N,5)`. Sum across references for expected adjacent hits.
4. **Count.** Exact requires an identical ordered event sequence. Adjacent requires a consecutive pair in one reviewed path, counting each reference once. Subtract successive reference counts (references → generated → retained → exact) to locate losses. `proposals` and `candidates` are total inventories before and after pruning. `edgeReads` sums the lengths of all reviews, counting repeated events again. In v2 with half switching and equality, gap and peak required 43.09 and 57.69 event reads per 20 paths respectively. Equal path budgets can therefore imply different workloads.

The four families share background events. Seeds 42–44 are repeat fits on the same data. Alias draws are perturbations of those same paths. Neither repetition increases the 120 distinct references per simulation. These descriptive results do not estimate the frequency of account changes, model performance after retraining or real-world path attribution.

## Reproduce

Use Python 3.11 or newer from this directory. The independent checker needs only the standard library, the four released result files and the sibling `atlas_families/results/{principals.json,v1.json.gz,v2.json.gz}`. It pins the three input digests, rebuilds paths chronologically, tests all proper subpaths, recomputes rankings and checks the numeric outputs to nine decimal places.

```powershell
python -B verify.py
python -B study.py --out recheck
python -B verify.py --directory recheck
```

The generator reuses the sibling `context.py` and `report.py` and writes to `results` by default. [Summary](results/summary.csv) averages fit seeds within family and sums families per draw. [Family rows](results/families.csv) keep each fit separate. Both report means and the observed minimum and maximum exact hits across assignments. [Draw rows](results/draws.csv.gz) retain the full ledger. Seed-independent controls appear once with a dash in the seed field. The paired table covers the half-switch condition and deterministic rankings, since the uniform control reports expectations without sampling a specific five-path set.
