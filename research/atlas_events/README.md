# Tracepoint event retrieval audit

The same 250,050 later LANL events have 50 archived annotation matches. This retrospective audit uses saved scores and a previously examined test partition. It fits no new neural or tree model. The budgets and source lookup were chosen after inspecting this study. These results describe the retained archive.

## Reproduce the results

Run the first command from this directory with Python 3.11 or later. It needs only the files here and the standard library.

```powershell
python verify.py
```

The verifier checks the output hashes in [receipt.json](receipt.json). From [tagged_ranks.csv](tagged_ranks.csv) and [common_ranks.csv](common_ranks.csv) it recalculates average precision (AP), tagged retrieval, sharp tie bounds, covered-tag retrieval, shared review and paired tag counts. It checks the source and interval totals and compares the results to the CSVs and viewer JSON. These compact ledgers allow an arithmetic audit. They cannot establish the authenticity of the underlying data or reconstruct scores for new events.

In the original project, run the following commands from the repository root. These require the archived inputs listed in the receipt, including 132 cached prefix fragments under `.build/observed-lanl-shifts`. The replay used Python 3.11, NumPy 2.4.6 and Polars 1.43.2.

```powershell
.venv\Scripts\python.exe -B research/atlas_events/analyze.py --out research/atlas_events/replay
.venv\Scripts\python.exe -B research/atlas_events/test_analyze.py -v
```

The first command writes a separate result directory. The test suite also rebuilds all ledgers in a temporary directory when the local archives are available, verifies them independently and compares the receipt byte for byte. `analyze.py --root PATH` selects a different project root. The cached prefix extraction procedure is in `scripts/observed_lanl_coverage.py` in that project. This audit reuses that extraction and its 50 archived tags. It does not re-extract the raw gzip files.

## Equal review counts

One review means one event in the whole test partition. These are retrospective top-k lists. An online queue would require a separate decision rule. A hit is membership in the 50 tagged events. An unmatched row has unknown status.

| Reviews | TGNN | History tree | Broader tree | With possible earlier evidence, respectively |
|---:|---:|---:|---:|---:|
| 25 | 24 | 21 | 23 | 0 / 0 / 0 |
| 50 | 30 | 22 | 30 | 1 / 1 / 3 |
| 100 | 34 | 25 | 35 | 2 / 1 / 3 |
| 152 | 34 | 30 | 37 | 2 / 2 / 3 |
| 246 | 34 | 33 | 39 | 2 / 2 / 4 |
| 500 | 36 | 40 | 41 | 2 / 2 / 4 |
| 1,000 | 41 | 43 | 42 | 4 / 3 / 5 |

The TGNN reaches its 34th tag at rank 86 and its 35th at 343. At 246 reviews the graph and history tree share 171 events, with 31 common tags, three graph-only, two history-only and 14 missed by both. The graph and broader tree share only 44 reviews, yet all 34 tags found by the graph appear among the broader tree's 39. The broader tree uses a different feature set and training procedure. At its original frozen cutoff it retrieved 37 in 152 reviews. The two other models each admitted 246 reviews at their own validation cutoffs.

The three models' displayed tag and covered-tag counts are invariant to the order within score ties at the budgets in the table. Across all budgets the order is descending by saved score, then ascending by the SHA-256 digest of the unpadded ASCII decimal event ID. If a boundary group has size m, contains p tags and contributes r rows, the fewest tags admitted from it is max(0, r + p − m) and the most is min(r, p). The same calculation applies to covered tags. Overlap uses the fixed digest order. AP uses precision at the end of each complete score group weighted by the fraction of tags it contains.

## What the source and predecessor checks establish

The exploratory source-only rule marks every event whose source host supplied at least one training tag. No destination, timing, validation or test labels enter the lookup. Three of the four training sources reappear as test sources. Two account for every test tag. The binary rule identifies 52 of 52 validation tags in 59 rows and 50 of 50 test tags in 61 rows (AP 0.81967). Those 61 events are tied. At 25 reviews the attainable interval is 14–25 tags, and at 50 it is 39–50. A budget above 61 can add only unmatched rows. The lookup demonstrates host recurrence and the consequences of outcome-dependent sampling. It cannot establish what the graph learned or how an unseen tagged source would rank.

Seven label-directed windows each start at an eight-hour shift boundary and end at the last archived tag in that shift. In these identical windows, the lookup admits 55 of 47,298 retained events and 892 of 12,550,270 unthinned LogOn records. Both sets include the same 50 archived tags. These selected windows cannot estimate deployment performance. The 842 remaining raw rows are outside this tagged set and have no adjudicated status in this analysis.

Each tagged terminal is joined by original LogOn ordinal, timestamp and directed endpoints. Possible earlier evidence requires a successful earlier A → B event before the tagged B → C event within that shift, with three distinct hosts. Archived TGNN and tree scores remain those of the sampled stream. The unthinned records supply only structural context. All 10 covered tags come from one source, and all 40 uncovered tags come from the other. At 246 reviews the covered hits of the three models share one directed pair and one nearest earlier event in one shift. A five-minute maximum gap leaves just two covered tags, neither retrieved by these three models within 1,000 reviews. The release supplies no causal predecessor label. Repeated observations from two sources also undermine independent-event inference.

## Files

* [budget.json](budget.json) feeds the offline viewer. [budget.csv](budget.csv) and [overlap.csv](overlap.csv) contain each integer budget from 1 to 500 plus 750 and 1,000.
* [tagged_ranks.csv](tagged_ranks.csv) holds 1-based ranks and inclusive tie intervals. [common_ranks.csv](common_ranks.csv) links the first 1,000 graph positions to the corresponding tree positions, including unmatched events.
* [current_only.csv](current_only.csv) records the top tie for each current-only control. Each ties all 50 tags among 26,348 rows and admits zero with its original unsplit cutoff.
* [source_control.csv](source_control.csv), [source_hosts.csv](source_hosts.csv) and [prefix_workload.csv](prefix_workload.csv) separate per-split totals, per-source counts and matched windows.
