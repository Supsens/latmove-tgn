# Repository map

[Project overview](../README.md) · [Walkthrough](../START-HERE.md) · [Research index](../research/README.md) · [Earlier editions](editions.md)

Start with the application you want to run. The offline viewer, case journal and older research dashboard have different data sources.

## Applications

| Application | How to open it | Where to make changes |
|---|---|---|
| Tracepoint Atlas | [Start-Atlas.cmd](../Start-Atlas.cmd) or the [standalone HTML](../delivery/atlas/Tracepoint-Atlas.html) | [Browser modules](../demo/atlas/), [study data](../research/) and [HTML builder](../scripts/build_atlas.py). Edit the sources and rebuild the file. |
| Analyst journal | [Start-Tracepoint.cmd](../Start-Tracepoint.cmd) on port 8025. Add `--atlas` to open Atlas through the server. | [Console](../demo/ops-console/), [replay data](../demo/ops-data/), [server](../scripts/tracepoint.py) and [workbench guide](phase2/mentor-workbench.md). Local notes live under `runtime/tracepoint/` by default. |
| Research dashboard | [start_app.ps1](../start_app.ps1) and [stop_app.ps1](../stop_app.ps1). See the [dashboard guide](getting-started.md). | [Next.js dashboard](../dashboard/) on port 3000 and [research API](../src/latmove_tgn/api/) on port 8000. The comparison table reads the saved results package; replay requires local run files. |
| Earlier LANL slice console | [Server](../app/server.py) and [design notes](design/lanl-console.md) | [Static UI](../app/static/), [training scripts](../train/) and [slice results](../artifacts/lanl-slice/). This edition has its own model and data assumptions. |

The separate [web project](../web/) has its own [package scripts](../web/package.json). For historical Windows launchers, papers, rebuild scripts and matching results, use the [edition index](editions.md).

## Research and writing

| Location | Contents |
|---|---|
| [Astra plan](../astra_6.3_plan.md) | Current work, verified results, outstanding studies and release decisions. The two dated Phase 2 plans at the root are retained for older protocol references. |
| [research/](../research/README.md) | Each Atlas study groups its design, code, retained results and checks. Start with the [continuous protocol](../research/atlas_continuous/PROTOCOL.md) for the next study. |
| [paper/](../paper/) | The [Atlas LaTeX project](../paper/atlas/source/) and manuscripts from earlier studies. Match each manuscript to its own results. |
| [delivery/](../delivery/) | Shareable viewers, archives, reports and historical Windows builds. The [Atlas directory](../delivery/atlas/) contains the current HTML and an earlier Windows build. |
| [submission/](../submission/START_HERE.md) and [templates](templates/) | Phase I hand-in and original report and presentation templates. |
| [Study roadmap](../STUDY-ROADMAP.md) and [study-material/](../study-material/) | Reading sequence, presentation scripts, workbooks and viva preparation. |
| [docs/](./) | [Architecture](architecture.md), [data protocol](dataset-protocol.md), [experiment protocol](experiment-protocol.md), [results guide](results-guide.md) and earlier design records. |

## Data and results

Keep research data and generated files in their own directories. Reformatting a table, changing its line endings or dropping a figure into a validated results directory can invalidate a study.

| Location | What belongs there |
|---|---|
| [data/fixtures/](../data/fixtures/) and [data/scenarios/](../data/scenarios/) | Small test inputs and controlled scenarios. Use [dev.yaml](../configs/dev.yaml) for the fixture pipeline. |
| `data/raw/lanl/` and `data/processed/` | Local archives and derived partitions. The [download receipt](../data/raw/download_receipt.json) records earlier downloads. Verify the actual files before rerunning a study. |
| `artifacts/runs/` | Local per-run scores, thresholds, alerts, paths, checkpoints and validation reports. Git ignores this cache. A fresh clone can display Atlas without it. |
| [results/](../results/) | Earlier LANL package: [manifest](../results/manifest.json), [split counts](../results/dataset_statistics.csv), [per-seed metrics](../results/per_seed/metrics.csv), [tables](../results/tables/), [figures](../results/figures/) and [limitations](../results/limitations.md). [Scenario results](../results/scenario/) are handled separately. |
| [artifacts/lanl-slice/](../artifacts/lanl-slice/) and [artifacts/scenario-smoke/](../artifacts/scenario-smoke/) | Compact LANL study outputs and scenario smoke-test tables, kept outside the validated package. |
| [results_final_delivery/](../results_final_delivery/README.md), [results_mentor/](../results_mentor/README.md) and [results_tgn_jev_study/](../results_tgn_jev_study/README.md) | Evidence for the earlier mentor and hybrid studies. Other `results_*` directories retain intermediate matrices, runs by seed and shards. |
| `.build/` | Ignored local output for temporary reports and trial builds. Use a fresh directory for each rerun. Keep confidential data outside shared folders. |

## Python and JavaScript development

The [Python package](../src/latmove_tgn/) uses [pyproject.toml](../pyproject.toml) and [uv.lock](../uv.lock). From the repository root, run `uv sync --locked --extra dev` for development. Install the dashboard dependencies with `npm --prefix dashboard ci` for its tests and the Atlas browser checks.

| Task | Source |
|---|---|
| Define configurations and event records | [Configs](../configs/), [validation](../src/latmove_tgn/config.py), [shared records](../src/latmove_tgn/contracts.py) and [contract examples](../contracts/) |
| Read records, reconcile annotations and split by time | [Data processing](../src/latmove_tgn/data/) and [dataset adapters](../src/latmove_tgn/datasets/) |
| Compute features, fit a scorer or change memory | [Features](../src/latmove_tgn/features/), [models](../src/latmove_tgn/models/) and [training](../src/latmove_tgn/training/) |
| Set thresholds, calculate metrics and reconstruct paths | [Evaluation](../src/latmove_tgn/evaluation/), [paths](../src/latmove_tgn/paths/) and [reporting](../src/latmove_tgn/reporting/) |
| Test a change | [Python tests](../tests/), [API contract tests](../tests/integration/test_api_contract.py), [console tests](../demo/ops-console/tests/) and [Atlas verification](../research/README.md#verification) |

The earlier LANL pipeline runs [preprocessing](../scripts/preprocess_lanl.py), [dataset audit](../scripts/audit_dataset.py), [experiments](../scripts/run_experiments.py) and [reporting](../scripts/build_results.py). All events in a single second use the history available before that second. Models update their state after scoring the batch. See [the dashboard guide](getting-started.md) before running this pipeline against a new dataset.
