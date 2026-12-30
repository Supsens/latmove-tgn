# Earlier LANL results and paper-writing guide

Use this guide with the earlier [LANL dashboard](getting-started.md). For the current Atlas paper, follow the [research index](../research/README.md). Report numbers from one validated package at a time. The dashboard home page runs a controlled simulation with its own metrics.

## What this paper can claim

The archived [split counts](../results/dataset_statistics.csv) are 5,000 training, 100,000 validation and 50,700 test events. They describe a selected subset of LANL. The current [paper configuration](../configs/paper.yaml) samples untagged rows at a fixed stride, with caps of 25,000, 100,000 and 100,000, and retains matched tags. For a new run, use [separate output paths](getting-started.md#optional-run-a-separate-experiment) and report the actual split counts in that run's `dataset_statistics.csv`.

**Primary metric: average precision (AP).** The test set is extremely
imbalanced. F1, precision, and recall are secondary and are tied to a frozen
alert budget (10, 100, or 1,000 alerts per million validation events). Low F1
is a valid finding when the budget is tight. Do not rewrite F1 to look better.

Quote mean ± standard deviation (and CIs from `tables/comparison.csv`) across
seeds 42, 43, and 44. If CIs overlap, say the difference is not
confidence-separated.

## Start from validated output

Before copying any number:

```powershell
.\.venv\Scripts\python.exe scripts\build_results.py --output results --validate-only
```

Then record the `results/manifest.json` hash, generation time, reporting seed, dataset hash, source run IDs, and Git revision from the underlying run manifests.

## Which file to use

- Use `tables/comparison.csv` for complete analysis, plotting, and confidence intervals.
- Use `tables/paper_comparison.csv` for a compact spreadsheet view.
- Use `tables/paper_comparison.tex` for the initial LaTeX table, then adjust only presentation—not values.
- Use `per_seed/metrics.csv` for significance/variability discussion.
- Use `dataset_statistics.csv` for the dataset section.
- Use vector PDFs for the paper and PNGs for slides/mentor previews.
- Use `limitations.md` as the minimum limitation checklist.
- Use `summary.json` when values must be consumed by code.

## Comparison-table columns

Key identifiers:

- `dataset_name`, `dataset_hash`;
- `model_name`;
- `alert_budget_per_million`;
- `seed_count`, `seeds`.

For each metric, the table provides mean, standard deviation, and bootstrap interval fields. Runtime and memory are descriptive resource measurements, not hardware-independent benchmarks.

`best_f1` and `best_false_alerts` are reporting aids. They are not statistical tests.

## Recommended paper tables

### Main LANL event table

Rows: Pair Rarity, Isolation Forest, GRU, GraphSAGE, TGN.

Columns: AP, F1, recall, false alerts per million label-0 (unlabelled) test events, runtime, memory. Include `mean ± SD`, the configured versus achieved validation alert target, and state that label-0 events are not confirmed benign.

### TGN ablation table

Rows: full TGN and three ablations. Discuss which component changed AP/F1 and whether the change persists across seeds.

### Path-status table

Use `tables/path_metrics.csv` to report that LANL path truth is unavailable and
reconstructed alert sequences are exploratory and unvalidated. Do not present a
controlled-scenario path table: the production experiment matrix does not run
`ScenarioAdapter`. Its code and fixtures are optional future/standalone assets.

## Recommended figures

- `model_comparison.pdf`: primary metric comparison.
- `precision_recall.pdf`: seed curves and seed-mean ranking comparison.
- `runtime_memory.pdf`: accuracy/resource trade-off.
- `tgn_ablation.pdf`: component contribution.

Do not redraw a figure from manually copied values. Regenerate it from the CSV or modify the tracked reporting code and rebuild all results.

## Suggested experimental-setup paragraph

> We evaluated directed authentication events in chronological order using half-open train, validation, and test intervals. All equal-timestamp events were scored atomically from state available strictly before the timestamp. Models were fitted on training data only. Alert thresholds were chosen on validation scores for a stated alerts-per-million budget and then frozen for test replay. We report three configured seeds and retain all seed-level outcomes.

Replace “three” if the final configuration changes.

## Suggested result language

If TGN is better and variability supports the claim:

> On the configured LANL research subset, TGN obtained the highest mean average precision at [value], compared with [baseline] at [value]. Across seeds, TGN varied by [SD/CI]. At a target alert budget of [budget] per million validation events (achieved [count/rate]), its test F1 was [value] with [false-alert value] false alerts per million label-0 (unlabelled) test events; label-0 does not mean confirmed benign.

If tied/inconclusive:

> Mean performance differed numerically, but the seed variability did not support a strong superiority claim under this configuration.

If a baseline wins:

> The [baseline] outperformed TGN on [metric] in this subset, indicating that [careful interpretation grounded in the data].

The code intentionally preserves all three outcomes.

## Checks before submission

- Results manifest validation passes.
- Dataset hash in the paper matches the table.
- Seed list and configured validation alert target appear in every relevant caption.
- AP is not confused with thresholded precision.
- False alerts are reported per million label-0 (unlabelled) test events, and the paper states that this is not confirmed-benign truth.
- All times are LANL-relative, not calendar dates.
- LANL reconstructed paths are labelled exploratory/unvalidated and no controlled-scenario result is claimed.
- Subset size and selection rules are disclosed.
- No claim says all unlabelled events are benign.
- No claim says the prototype inspects live traffic.
- Environment/Git revision are archived.
