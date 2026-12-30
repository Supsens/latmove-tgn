# Archived path-first results

This exploratory replay uses one previously assessed independent public
site (PicoDomain, two evidence views of the **same** documented route) and
one project-generated control (AuthChain v2). See the
[locked method](../../../../docs/phase3/path-method.md) for exact candidate,
clock, ranking, cutoff, eligibility and matching semantics. These four
arms are a transparent pair-rarity rule and bottleneck aggregations of
three frozen **event** models, not supervised path heads.

| View | Documented completed | Ordered evidence | Generated exact | Ranked exact before budget | Reviewed exact | Cases / 8h shifts (per arm) |
|---|---:|---:|---:|---:|---:|---:|
| PicoDomain authentication, host/time only | 1 | 0 | 0 | 0 | 0 | 28 / 9 |
| Same PicoDomain route, TCP completed, host/time only | 1 | 1 | 0 | 0 | 0 | 39 / 9 |
| AuthChain synthetic, event-ID linked | 101 | 101 | 101 | 98–99 | 0 | 5 / 1 |

AuthChain has 120 documented synthetic paths, including 19 with an
explicitly failed hop excluded from the completed-path endpoint. The
matched before-budget AuthChain routes are 99 for pair rarity and TGNN,
98 for history XGBoost and the TGNN/XGBoost event stack. The 9 PicoDomain
shifts are all shifts in the three documented UTC dates, not a claim of
continuous source health. Some shifts have fewer than five distinct
routes; they remain in the denominator. The nominations are fixed-budget,
retrospective top five, not an online alert cutoff. Review zero is not a
claim that everything else is benign; no unmatched case was independently
adjudicated as a false positive. No arm recovered the first hop as the
first edge of a reviewed route.

PicoDomain strict authentication has 2/0/0 compatible archived rows by
hop. The TCP view has 2/2/1 (TCP completion, not authenticated access).
Its four admissible two-hop event sequences reach the sole compatible
third event in 442 s. The terminal three-hop beam retained all 32 of its
allowed slots, each with a start at least 720 s more recent than any of
those compatible prefixes. Therefore shorter-span pruning, not a ranking
cutoff, excluded the sole reference from the TCP candidate stream. This is
a post-join diagnostic; the beam was not retuned.

Legacy comparison: with the archived one-percent **event** gate,
each original model admitted 17 authentication, 36 TCP and 12 synthetic
events respectively. The legacy builder generated 10–16 authentication
paths and no TCP or synthetic paths. At its inherited frozen thresholds
all three views were silent. This is a comparison of where each
pipeline loses coverage, not a single-variable ablation: the beam,
deduplication, and review units also changed. The path-first stream
retains 38,736 strict, 103,502 TCP and 40,117 synthetic event sequences
before deduplication; those are proposal counts, not adjudicated routes.

## Reproduce from retained scores

From the project root with the project Python environment:

```powershell
python -m scripts.nov29_paths_predict
python -m scripts.nov29_paths_evaluate --publish-aggregates delivery/phase3/results/paths
python -m pytest -q tests/phase3/test_candidates.py tests/phase3/test_path_benchmark.py
```

Prediction uses the pinned historical label-free Parquet exports and
their receipts, not raw telemetry rescoring; it writes the shared
candidate Parquets and rank files under
`results_final_delivery/phase3_paths/prediction`. Evaluation first
verifies all prediction digests, then joins separately stored historical
references. This is a reproducible integrity check, not independent blind
custody or a signed independent attestation. To rebuild into an empty
working directory, use `--out <dir>/prediction` on prediction and
`--predictions <dir>/prediction --out <dir>` on evaluation.

- `comparison.csv`: review results and primary denominators by arm/view.
- `waterfall.csv`: completed, observable, generated, ranked, reviewed.
- `hop_waterfall.csv`: compatible observations and prefix progression by hop and reference length.
- `shift_workload.csv`: cases, unique routes, cutoff ties and silent shifts.
- `tcp_beam_audit.json`: terminal-beam diagnostic above.
- `analysis_receipt.json`: SHA-256 digests of inputs, prediction artefacts,
  and all quantitative outputs; per-length attempted/retained/pruned counts.
