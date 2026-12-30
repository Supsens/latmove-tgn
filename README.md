# Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks

## Tracepoint Atlas · Team 05

[Open the offline prototype](delivery/atlas/Tracepoint-Atlas.html) · [Read the manuscript](delivery/atlas/Tracepoint.pdf) · [Edit the LaTeX](delivery/atlas/Tracepoint-LaTeX.zip) · [Review the evidence](delivery/atlas/Tracepoint-Atlas-Review.zip) · [Run the Windows workstation](delivery/atlas/Tracepoint-Atlas-Windows.zip) · [Track progress](astra_6.3_plan.md)

Start with [the Atlas guide](delivery/atlas/README.md). The opening case shows how five simulated logins produce three alerts and a two-edge fragment. The LANL lab runs trained temporal graph weights locally. Event ranking separates the effects of missing history from competition for review. The methods section identifies each public source and its evaluation limits.

On Windows, double-click `Start-Atlas.cmd` for the browser version. Run `Start-Tracepoint.cmd --atlas` from the repository to open the optional local server and analyst journal. The single HTML file works without Python or a network connection.

## Earlier studies and training materials

[Learn the theory and code in one week, with an optional second week](STUDY-ROADMAP.md). Printable workbooks: [Week 1](study-material/Tracepoint-Week-1.pdf) and [optional Week 2](study-material/Tracepoint-Week-2.pdf).

**Earlier journal and prototype.** [Final PDF](delivery/journal/Tracepoint-Journal-Paper.pdf) · [editable LaTeX](delivery/journal/Tracepoint-Journal-LaTeX.zip) · [offline Windows workstation](delivery/journal/Tracepoint-Journal-Windows.zip) · [interactive results](delivery/journal/Tracepoint-Paths.html). The journal covers the prospective 48-block authentication experiment, the enterprise replay and the independent production-call transfer tests.

**Verified-path study · 28 November 2026.** [Read the paper](delivery/observed-edition/Tracepoint-Paper.pdf), [inspect scored transactions](delivery/observed-edition/Tracepoint-Paths.html) or [extract the Windows kit](delivery/Tracepoint-Observed-Paths.zip). The study tests exact event pairs on continuously recorded service traffic and revisits the original tagged LANL sign-ins using unthinned logs. [Walkthrough and local scoring](delivery/observed-edition/README.md).

**Earlier continuity study.** [Paper](delivery/continuity-edition/Tracepoint-Paper.pdf), [synthetic and LANL queues](delivery/continuity-edition/Tracepoint-Study.html), [Windows presentation kit](delivery/Tracepoint-Continuity-Edition.zip) and [reproduction instructions](delivery/continuity-edition/README.md).

**Earlier eight-draw review edition.** [Original five-page paper](delivery/review-edition/Tracepoint-Paper.pdf) · [original budget figure](delivery/review-edition/Review-Budget-Explorer.html) · [archived kit](delivery/Tracepoint-Review-Edition.zip).

**Earlier Phase 3 hand-in.** [Archived release guide, paper, Windows app and results](delivery/phase3/README.md). [Regenerate the earlier submission tables](Rebuild-Phase3.cmd).

**Mentor presentation:** [Start here: project deliverables and three-minute demonstration](START-HERE.md).

**Multi-source training:** [Results and defense walkthrough](docs/phase2/multisite-defense.md) · [TGNN, XGBoost, and hybrid rankings](delivery/results/multisite/ranking.csv) · [what the models covered in labeled groups](delivery/results/multisite/chain_coverage.csv). To replay the three frozen detectors locally on the same historical case as the analyst console, run [Start-Multisite-Shadow.cmd](Start-Multisite-Shadow.cmd). It is a read-only source-workspace companion, not a new live alert feed.

**Cross-dataset results:** [five frozen models ranked on new published authentication datasets](delivery/results/new_datasets/ranking.csv) · [which sources support accuracy, workload only, or neither](delivery/results/new_datasets/coverage.csv) · [supervised temporal model on LANL and the previous simulation](delivery/results/supervised_shadow/comparison.csv). The operational app does not show research results. To score your own authorized, pseudonymized export in a separate offline shadow evaluation, see [the shadow evaluation guide](docs/phase2/shadow-scoring.md).

**What counts as evidence for the title?** We distinguish (1) ranking an internal authentication or identifying the first annotated step, (2) reconstructing a complete path in event order, and (3) testing on a technique family excluded from training and validation. [Family-level results](delivery/results/authchain_path/family_comparison.csv) and [per-seed evidence grades](delivery/results/authchain_path/seed_cells.csv) keep those outcomes separate. Two historical exact hits are not backed by retained prediction sequences; none of the directly checked cells shows exact recovery.

In the local app, open alert **13438830** to inspect two eligible earlier observations and compare **12428700** for an example without a qualifying predecessor. The console labels its source, preserves event identifiers and does not claim that either recorded sign-in proves initial compromise. Full demo instructions are in the [analyst workbench guide](docs/phase2/mentor-workbench.md).

## Run Tracepoint, the local analyst console

Double-click **[Start-Tracepoint.cmd](Start-Tracepoint.cmd)**. It starts the local server and opens [http://127.0.0.1:8025](http://127.0.0.1:8025). The existing [Start-Computer-Lab.cmd](Start-Computer-Lab.cmd) shortcut opens the same app. The preinstalled project environment is sufficient: no Kaggle or Colab login, GPU, JavaScript build, or full LANL download is required for the console.

Start in **Operations overview**. Explore observed authentication links, open a flagged event, inspect the source and destination, assign it, write a review and save. Open **Activity** to see the saved decision. **Add event** accepts new local observations; the JSONL connector supports bulk imports. The app does not discover or modify computers. A detector flag is a lead, not proof of compromise.

- [Mentor walkthrough, architecture, API, storage and verification](docs/phase2/mentor-workbench.md)
- Initial evidence: 87 observed authentication events, 64 anonymized hosts and seven historical TGN flags. The packaged slice is not a complete recording of those hosts.
- Analyst decisions and locally submitted records persist under `runtime/tracepoint/`. Starting the service again keeps the existing cases and notes. Do not put real passwords or identifying information in the journal.
- The operations app does **not** display research leaderboards, serve paper files, or regenerate results at startup.
- **Import log** accepts an existing Windows Security XML export (4624/4625) or anonymized JSONL. Windows host/account values are pseudonymized locally before analyst review; the app never opens the live system log.

## Research paper and results (separate from the app)

**Final mentor deliverables:** [Research paper](paper/final/Tracepoint-Research-Paper.pdf) · [editable LaTeX](paper/final/Tracepoint-LaTeX-Source.zip) · [regenerable results](delivery/results/README.md) · [offline application ZIP](delivery/Tracepoint-Windows-x64.zip). Use the root [Rebuild-Final-Results.cmd](Rebuild-Final-Results.cmd) to recreate a missing `delivery/results/`. For exact reproduction steps and a short demonstration, see [START-HERE.md](START-HERE.md).

Full-stream Kev average precision (AP) was not measured on either prepared LANL or the public simulation. On both datasets, neither permitted T4 precision setting reproduced the tuned head's CPU reference scores closely enough on 96 training rows. The runs stopped before scoring validation or test events. This does not affect the [18 non-Kev comparisons on the full 90,000-event simulation test](delivery/results/external_synthetic/full_test.csv) or the completed Kev panels: [1,050 LANL events](delivery/results/lanl_kev/test_panel.csv) and [512 simulation events](delivery/results/external_synthetic/kev_uniform_panel.csv). Panel AP applies only to the sampled events.

Earlier reports and intermediate experiment-specific materials are retained below for traceability:

- [Mentor results, figures and provenance](results_mentor/README.md) · [Rebuild-Mentor-Results.cmd](Rebuild-Mentor-Results.cmd)
- [Analyst-edition paper (PDF)](paper/phase2/analyst-manuscript/phase2-analyst-manuscript.pdf) · [LaTeX sources](paper/phase2/analyst-manuscript/phase2-analyst-latex.zip) · [evidence and build instructions](paper/phase2/analyst-manuscript/EVIDENCE.md)
- [Previous 18-page manuscript](paper/phase2/journal-manuscript/EVIDENCE.md) · [journal options](paper/phase2/JOURNAL-OPTIONS.md)
- [TGN + pair-rarity validation experiment](results_tgn_jev_study/mentor_fusion/README.md) · [XGBoost/TGN comparison](results_tgn_jev_study/xgb_tgn_fixed/comparison.csv) · [Kev decision-head receipt on its separate task](results_tgn_jev_study/kev_pointer_rtx3050_seed42/metrics.json)
- [Prototype inference bundle](docs/phase2/local-trained-prototype.md) · [experiment index](results_tgn_jev_study/README.md) · [execution plan](docs/superpowers/plans/2026-11-24-tgn-jev-research-and-prototype.md) · [Phase 2 ledger](docs/phase2/progress.md)

Double-click **Rebuild-Mentor-Results.cmd** to recreate `results_mentor/` from the archived inputs. To demonstrate creating the outputs without touching an existing folder, run `.\Rebuild-Mentor-Results.cmd --out .build/mentor-rebuild-demo`. This rebuilds reports, **not** training runs. Keep the source archives and check each study's provenance; the different protocols are not one leaderboard. The older `results/` package below has its own reproduction instructions.

## Project foundation

A completely local, reproducible research prototype for detecting anomalous authentication edges and exploratorily reconstructing suspicious alert sequences. It compares a temporal graph neural network (TGN/TGNN) against Pair Rarity, Isolation Forest, GRU, and GraphSAGE under the same chronological protocol, then turns immutable run artifacts into paper-ready tables, figures, and an interactive replay dashboard.

The central research rule is simple: **the code never manufactures a TGNN win**. Every value in `results/` is regenerated from saved predictions. If a baseline wins, ties, or produces an inconclusive comparison, that result remains visible.

## Delivered paper-run snapshot

Numbers below are from a previous laptop subset. After changing
`configs/paper.yaml` (25,000 train events, 10 epochs), regenerate with
`.\run_project.ps1 -ForcePreprocess -SkipDownload` and quote only the new
`results/` package. Do not mix demo-page scores into the paper.

The completed LANL paper run uses dataset identity
`e947b9bfe983c75049f129a09dcdfda91dc194f505bbbd9fa4dffad3cbd726a8`,
three seeds, and alert targets of 10, 100, and 1,000 validation alerts per
million. It generated 72 validated immutable run artifacts. The primary ranking
metric is average precision (AP), because the evaluation set is highly
imbalanced.

| Method | Mean AP | Mean F1 at 1,000/M | Interpretation |
|---|---:|---:|---|
| TGN without edge features | 0.1822 | 0.0159 | Highest mean AP across all tested methods and ablations. |
| GRU | 0.1344 | 0.0224 | Strongest primary baseline and highest mean F1. |
| GraphSAGE | 0.0812 | 0.0000 | Static-graph baseline. |
| Base TGN | 0.0513 | 0.0028 | Did not beat GRU or GraphSAGE on mean AP. |
| Isolation Forest | 0.0308 | 0.0000 | Traditional-ML baseline. |
| Pair Rarity | 0.0304 | 0.0000 | Transparent frequency baseline. |

This supports a narrower and more defensible conclusion than “TGN always
wins”: the best temporal-graph variant produced the highest mean AP, while the
base TGN did not, indicating that the current edge-feature encoding is
harmful. The AP confidence intervals for the best variant and GRU overlap, so
the mean advantage is not presented as statistically conclusive. Exact
per-seed values, intervals, alert-budget behavior, and limitations are in
`results/`; do not replace them with the rounded snapshot above.

## What is included

- Official LANL `auth.txt.gz` and `redteam.txt.gz` acquisition with resumable downloads, disk checks, SHA-256 receipts, and no stored email address.
- Streaming parsing and exact red-team label joins without expanding the multi-gigabyte archive in place.
- Strict chronological train/validation/test partitions and equal-timestamp atomic scoring.
- Past-only authentication features with leakage audits.
- Five comparison methods: Pair Rarity, Isolation Forest, GRU, GraphSAGE, and TGN.
- Three TGN ablations: no time encoding, no memory, and no edge features.
- Event-level metrics, validation-only alert-budget thresholds, runtime/memory measurements, and seed variability.
- Directional, chronological suspicious-path reconstruction.
- Optional controlled-scenario code and fixtures for future standalone protocol work. The production experiment matrix does not run them or generate controlled-scenario metrics.
- Immutable, hash-validated run directories in `artifacts/runs/`.
- A deletable and fully regenerable `results/` package with CSV, Markdown, LaTeX, PNG, and PDF artifacts.
- A read-only FastAPI service and a responsive Next.js comparison/replay dashboard.
- Automated Python, TypeScript, API, regeneration, and real-browser tests.

## Research pipeline quick start (not the analyst app)

Open PowerShell in the repository root (the directory containing
`run_project.ps1`). No developer-specific path is required.

Generate or reuse experiments and rebuild all research results:

```powershell
.\run_project.ps1
```

To open the historical **research** dashboard, start its separate API and frontend. For a mentor demonstration of analyst work, use **Start-Tracepoint.cmd** instead.

```powershell
.\start_app.ps1 -OpenBrowser
```

If local execution policy blocks a script, use the process-scoped bypass form:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_project.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_app.ps1 -OpenBrowser
```

The local services are:

- Dashboard: `http://127.0.0.1:3000`
- Research API: `http://127.0.0.1:8000`
- API documentation: `http://127.0.0.1:8000/docs`

The dashboard reads saved artifacts. It does not inspect live network traffic and does not retrain models.

For the separate frozen-model streaming demo on Windows, see [trained authentication replay](docs/phase2/local-trained-prototype.md). It uses sanitized recorded events and a local journal, not live network traffic.

New to the project? Read **[docs/getting-started.md](docs/getting-started.md)** first. It explains why F1 can be 0, how the live dashboard works, and how to train on a GPU.

## The result-regeneration guarantee

`results/` is derived output. It can be deleted safely while the immutable runs remain in `artifacts/runs/`.

```powershell
Remove-Item -LiteralPath ".\results" -Recurse -Force
.\run_project.ps1 -ReuseArtifacts
```

The second command atomically rebuilds every required table, figure, summary, limitation note, and provenance hash. Running `./run_project.ps1` without `-ReuseArtifacts` also works: existing valid run IDs are checked and reused, while missing runs are computed.

Verify the rebuilt package:

```powershell
.\.venv\Scripts\python.exe scripts\build_results.py --output results --validate-only
```

## First-time setup or a fresh clone

Required software:

- Windows PowerShell 5.1 or PowerShell 7
- Git
- [`uv`](https://docs.astral.sh/uv/) for the project-local Python 3.11 environment
- Node.js 20 or newer and npm
- Google Chrome for the automated dashboard flow
- Approximately 20 GB of free disk for dependencies, archives, processed data, runs, and results

`run_project.ps1` creates `.venv/` with `uv sync --extra dev` and installs dashboard packages with `npm ci` when necessary.

The default download uses the institutional Imperial College mirror of the LANL
release and requires no account:

```powershell
.\run_project.ps1
```

To use LANL's token-protected origin instead, set the address only in the current
PowerShell process:

```powershell
$env:LANL_DOWNLOAD_EMAIL = "your-address@example.com"
.\run_project.ps1 -DownloadSource official-token
Remove-Item Env:LANL_DOWNLOAD_EMAIL
```

The address is sent only to LANL's token endpoint and is not written to a
configuration, log, receipt, result, or Git-tracked file. The default mirror
serves the same published archive contents from `lanl.ma.ic.ac.uk`. Large
downloads use bounded, independently validated byte ranges, persist a resume
manifest, compute SHA-256, and publish the archive only after atomic assembly.

## Main commands

### Full paper pipeline

```powershell
.\run_project.ps1 -Config configs\paper.yaml
```

Stages:

1. Check `uv`, Node, npm, free disk, configuration, and local dependencies.
2. Download official LANL archives only if required and absent.
3. Create or reuse deterministic processed Parquet partitions.
4. Create or validate each immutable model/seed/alert-budget run.
5. Atomically rebuild `results/`.
6. Validate required files and SHA-256 hashes.
# Temporal Graph Neural Networks for Lateral Entry Attacks and Path Detection and Generalization to Unseen Attacks

[Learn the theory and code in one week, with an optional second week](STUDY-ROADMAP.md). Printable workbooks: [Week 1](study-material/Tracepoint-Week-1.pdf) and [optional Week 2](study-material/Tracepoint-Week-2.pdf).

**Major-project journal and prototype.** [Final PDF](delivery/journal/Tracepoint-Journal-Paper.pdf) · [editable LaTeX](delivery/journal/Tracepoint-Journal-LaTeX.zip) · [offline Windows workstation](delivery/journal/Tracepoint-Journal-Windows.zip) · [interactive results](delivery/journal/Tracepoint-Paths.html). The journal covers the prospective 48-block authentication experiment, the enterprise replay and the independent production-call transfer tests.

**Current verified-path study · 28 November 2026.** [Read the paper](delivery/observed-edition/Tracepoint-Paper.pdf), [inspect scored transactions](delivery/observed-edition/Tracepoint-Paths.html) or [extract the Windows kit](delivery/Tracepoint-Observed-Paths.zip). The study tests exact event pairs on continuously recorded service traffic and revisits the original tagged LANL sign-ins using unthinned logs. [Walkthrough and local scoring](delivery/observed-edition/README.md).

**Earlier continuity study.** [Paper](delivery/continuity-edition/Tracepoint-Paper.pdf), [synthetic and LANL queues](delivery/continuity-edition/Tracepoint-Study.html), [Windows presentation kit](delivery/Tracepoint-Continuity-Edition.zip) and [reproduction instructions](delivery/continuity-edition/README.md).

**Earlier eight-draw review edition.** [Original five-page paper](delivery/review-edition/Tracepoint-Paper.pdf) · [original budget figure](delivery/review-edition/Review-Budget-Explorer.html) · [archived kit](delivery/Tracepoint-Review-Edition.zip).

**Earlier Phase 3 hand-in.** [Archived release guide, paper, Windows app and results](delivery/phase3/README.md). [Regenerate the earlier submission tables](Rebuild-Phase3.cmd).

### Start the optional paper-results viewer
**Mentor presentation:** [Start here: project deliverables and three-minute demonstration](START-HERE.md).

**Multi-source training:** [Results and defense walkthrough](docs/phase2/multisite-defense.md) · [TGNN, XGBoost, and hybrid rankings](delivery/results/multisite/ranking.csv) · [what the models covered in labeled groups](delivery/results/multisite/chain_coverage.csv). To replay the three frozen detectors locally on the same historical case as the analyst console, run [Start-Multisite-Shadow.cmd](Start-Multisite-Shadow.cmd). It is a read-only source-workspace companion, not a new live alert feed.

**Cross-dataset results:** [five frozen models ranked on new published authentication datasets](delivery/results/new_datasets/ranking.csv) · [which sources support accuracy, workload only, or neither](delivery/results/new_datasets/coverage.csv) · [supervised temporal model on LANL and the previous simulation](delivery/results/supervised_shadow/comparison.csv). The operational app does not show research results. To score your own authorized, pseudonymized export in a separate offline shadow evaluation, see [the shadow evaluation guide](docs/phase2/shadow-scoring.md).

**What counts as evidence for the title?** We distinguish (1) ranking an internal authentication or identifying the first annotated step, (2) reconstructing a complete path in event order, and (3) testing on a technique family excluded from training and validation. [Family-level results](delivery/results/authchain_path/family_comparison.csv) and [per-seed evidence grades](delivery/results/authchain_path/seed_cells.csv) keep those outcomes separate. Two historical exact hits are not backed by retained prediction sequences; none of the directly checked cells shows exact recovery.

In the local app, open alert **13438830** to inspect two eligible earlier observations and compare **12428700** for an example without a qualifying predecessor. The console labels its source, preserves event identifiers and does not claim that either recorded sign-in proves initial compromise. Full demo instructions are in the [analyst workbench guide](docs/phase2/mentor-workbench.md).

## Run Tracepoint, the local analyst console

Double-click **[Start-Tracepoint.cmd](Start-Tracepoint.cmd)**. It starts the local server and opens [http://127.0.0.1:8025](http://127.0.0.1:8025). The existing [Start-Computer-Lab.cmd](Start-Computer-Lab.cmd) shortcut opens the same app. The preinstalled project environment is sufficient: no Kaggle or Colab login, GPU, JavaScript build, or full LANL download is required for the console.

Start in **Operations overview**. Explore observed authentication links, open a flagged event, inspect the source and destination, assign it, write a review and save. Open **Activity** to see the saved decision. **Add event** accepts new local observations; the JSONL connector supports bulk imports. The app does not discover or modify computers. A detector flag is a lead, not proof of compromise.

- [Mentor walkthrough, architecture, API, storage and verification](docs/phase2/mentor-workbench.md)
- Initial evidence: 87 observed authentication events, 64 anonymized hosts and seven historical TGN flags. The packaged slice is not a complete recording of those hosts.
- Analyst decisions and locally submitted records persist under `runtime/tracepoint/`. Starting the service again keeps the existing cases and notes. Do not put real passwords or identifying information in the journal.
- The operations app does **not** display research leaderboards, serve paper files, or regenerate results at startup.
- **Import log** accepts an existing Windows Security XML export (4624/4625) or anonymized JSONL. Windows host/account values are pseudonymized locally before analyst review; the app never opens the live system log.

## Research paper and results (separate from the app)

**Final mentor deliverables:** [Research paper](paper/final/Tracepoint-Research-Paper.pdf) · [editable LaTeX](paper/final/Tracepoint-LaTeX-Source.zip) · [regenerable results](delivery/results/README.md) · [offline application ZIP](delivery/Tracepoint-Windows-x64.zip). Use the root [Rebuild-Final-Results.cmd](Rebuild-Final-Results.cmd) to recreate a missing `delivery/results/`. For exact reproduction steps and a short demonstration, see [START-HERE.md](START-HERE.md).

Full-stream Kev average precision (AP) was not measured on either prepared LANL or the public simulation. On both datasets, neither permitted T4 precision setting reproduced the tuned head's CPU reference scores closely enough on 96 training rows. The runs stopped before scoring validation or test events. This does not affect the [18 non-Kev comparisons on the full 90,000-event simulation test](delivery/results/external_synthetic/full_test.csv) or the completed Kev panels: [1,050 LANL events](delivery/results/lanl_kev/test_panel.csv) and [512 simulation events](delivery/results/external_synthetic/kev_uniform_panel.csv). Panel AP applies only to the sampled events.

Earlier reports and intermediate experiment-specific materials are retained below for traceability:

- [Mentor results, figures and provenance](results_mentor/README.md) · [Rebuild-Mentor-Results.cmd](Rebuild-Mentor-Results.cmd)
- [Analyst-edition paper (PDF)](paper/phase2/analyst-manuscript/phase2-analyst-manuscript.pdf) · [LaTeX sources](paper/phase2/analyst-manuscript/phase2-analyst-latex.zip) · [evidence and build instructions](paper/phase2/analyst-manuscript/EVIDENCE.md)
- [Previous 18-page manuscript](paper/phase2/journal-manuscript/EVIDENCE.md) · [journal options](paper/phase2/JOURNAL-OPTIONS.md)
- [TGN + pair-rarity validation experiment](results_tgn_jev_study/mentor_fusion/README.md) · [XGBoost/TGN comparison](results_tgn_jev_study/xgb_tgn_fixed/comparison.csv) · [Kev decision-head receipt on its separate task](results_tgn_jev_study/kev_pointer_rtx3050_seed42/metrics.json)
- [Prototype inference bundle](docs/phase2/local-trained-prototype.md) · [experiment index](results_tgn_jev_study/README.md) · [execution plan](docs/superpowers/plans/2026-11-24-tgn-jev-research-and-prototype.md) · [Phase 2 ledger](docs/phase2/progress.md)

Double-click **Rebuild-Mentor-Results.cmd** to recreate `results_mentor/` from the archived inputs. To demonstrate creating the outputs without touching an existing folder, run `.\Rebuild-Mentor-Results.cmd --out .build/mentor-rebuild-demo`. This rebuilds reports, **not** training runs. Keep the source archives and check each study's provenance; the different protocols are not one leaderboard. The older `results/` package below has its own reproduction instructions.

## Project foundation

The split is half-open and chronological:

```text
train:      [0, train_end)
validation: [train_end, validation_end)
test:       [validation_end, end)
```

- Training labels are stripped before model fitting.
- Validation labels are used only to select an alert threshold for the configured operational budget.
- Test labels are used only after replay to calculate metrics.
- Feature vocabularies and neural weights cannot change during test replay.
- Scores, thresholds, alerts, path edges, configuration, environment, timing, and hashes are saved per run.

The paper configuration retains up to 5,000 training events, 100,000 validation
events, and 50,000 test-context events, while always retaining every matched
and unambiguous published red-team event. These are explicit laptop-benchmark limits, not a claim
of evaluating every LANL authentication. For a fixed model and seed, the model is
fitted and replayed once; the 10/100/1000 alerts-per-million variants reuse that
frozen score ranking and differ only in the validation-selected threshold. Each
threshold variant still receives its own immutable, hash-validated run directory.

See [dataset protocol](docs/dataset-protocol.md) and [experiment protocol](docs/experiment-protocol.md) for the exact rules.

## Compared methods

| Method | Category | What it tests |
|---|---|---|
| Pair Rarity | Transparent historical baseline | Whether an infrequent directed host pair is enough. |
| Isolation Forest | Traditional unsupervised ML | Whether causal tabular features separate unusual events. |
| GRU | Sequential neural baseline | Whether an event sequence model captures enough temporal state without graph aggregation. |
| GraphSAGE | Static graph neural network | Whether learned neighbourhood aggregation helps without per-event temporal memory. |
| TGN/TGNN | Temporal graph neural network | Whether node memory, time encoding, edge messages, and temporal neighbourhood context improve ranking. |
| TGN no time | Ablation | Contribution of explicit time encoding. |
| TGN no memory | Ablation | Contribution of persistent memory-derived temporal state; memory-derived temporal-neighbour context is also removed. |
| TGN no edge features | Ablation | Contribution of authentication-edge features. |

All methods see the same selected events, feature version, temporal boundaries, seeds, and threshold protocol.

## Metrics and interpretation

Primary event metrics:

- Average precision (AP): primary ranking metric for rare red-team events.
- Precision, recall, and F1 at the validation-selected threshold.
- False alerts per million label-0 (unlabelled) test events. This denominator is not a claim that every label-0 event is confirmed benign.
- Detection delay in LANL-relative seconds.
- Wall-clock runtime and resident-memory delta.

LANL supplies red-team events but no complete multi-hop path truth. Production
path metrics are therefore explicitly unavailable. `paths.json` contains
unvalidated reconstructed alert sequences for exploratory inspection, not
measured controlled-scenario results. The optional scenario adapter and fixtures
are not invoked by `run_project.ps1`.

The published `redteam.txt.gz` contains repeated identical four-field rows. The
preprocessor normalizes these to unique event keys before the exact join and
records raw, unique, and duplicate label-row counts in
`subset_manifest.json`. A unique key must still match exactly one authentication
event to enter evaluation. Keys unmatched among eligible `LogOn` rows inside
the configured half-open horizon, and keys matching multiple indistinguishable
rows, are excluded from ground truth. Exact reconciliation counts are carried
into the dataset audit and `results/dataset_statistics.csv`.

For the downloaded official archives, the reconciliation is: 749 raw label
rows, 715 unique keys, 34 duplicate label rows, 700 exact-one matches, 14
unmatched keys, and one ambiguous key covering two authentication rows. A
separate exhaustive raw-archive diagnostic found no authentication row in
either orientation for those same 14 unmatched keys; the enforced production
invariant nevertheless remains scoped to eligible `LogOn` rows in the fixed
experiment horizon.

Seed aggregates report mean, sample standard deviation, min/max, and a deterministic bootstrap 95% confidence interval. A difference should not be described as meaningful merely because one mean is numerically larger; inspect seed spread and confidence intervals.

## `results/` contents

| Path | Intended paper use |
|---|---|
| `summary.md` / `summary.json` | Executive result summary and machine-readable values. |
| `dataset_statistics.csv` | Split/class counts plus raw archive SHA-256 provenance for the experimental setup section. |
| `per_seed/metrics.csv` | Raw seed-level evidence and variability analysis. |
| `tables/comparison.*` | Comprehensive machine/audit table with means, SDs, and confidence intervals. |
| `tables/paper_comparison.csv` | Compact five-model comparison for spreadsheet analysis. |
| `tables/paper_comparison.md` | Compact mentor-readable comparison table. |
| `tables/paper_comparison.tex` | Compact LaTeX table with mean ± SD cells. |
| `tables/path_metrics.csv` | Explicit unavailable-truth status plus exploratory reconstruction status for each run. |
| `figures/model_comparison.*` | Main performance comparison in PNG and PDF. |
| `figures/precision_recall.*` | Per-seed and mean precision-recall curves for the five primary models. |
| `figures/runtime_memory.*` | Runtime/memory trade-off. |
| `figures/tgn_ablation.*` | TGN component ablation. |
| `limitations.md` | Claim boundaries to carry into the paper. |
| `manifest.json` | Source run IDs, reporting seed, generation time, and artifact hashes. |

Read [results guide](docs/results-guide.md) before copying values into a paper.

## Dashboard workflow

The top half is comparison-first:

- select an immutable run;
- inspect dataset hash and configured validation alert target;
- compare metrics and seed variability;
- review runtime and memory trade-offs.

The replay workspace then lets you:

- play, pause, reset, and change replay speed;
- filter by host and minimum score;
- select exact event IDs from the time rail or alert table;
- inspect source, destination, score, threshold, label, and relative time;
- highlight exact ordered reconstructed alert-sequence edges on a directional Cytoscape graph.

Replay is bounded alert evidence: the dashboard requests at most 2,000
thresholded alerts in deterministic time order and displays a truncation note
when a run contains more. The event API defaults to 2,000 rows and enforces a
maximum of 5,000 after half-open time and `alerts_only` filters.

The FastAPI service is read-only. API contract tests check that endpoint calls leave run file hashes and modification times unchanged.

## Repository map

```text
MajorProject/
├── configs/                 Research and development configurations
├── contracts/examples/      Validated API contract examples
├── dashboard/               Next.js comparison and replay interface
├── data/
│   ├── fixtures/            Tiny tracked integration fixture
│   ├── raw/lanl/            Ignored official compressed archives
│   ├── processed/           Ignored deterministic Parquet partitions
│   └── scenarios/           Optional standalone controlled-scenario fixtures
├── docs/                    Protocols, references, design, and source guides
├── scripts/                 Python command-line stages
├── src/latmove_tgn/         Data, features, models, paths, evaluation, API, reporting
├── tests/                   Unit and integration tests
├── artifacts/runs/          Ignored immutable experiment runs
├── results/                 Regenerable paper-ready result package
├── run_project.ps1          Main end-to-end command
├── Start-Tracepoint.cmd     Local analyst console (no paper or results)
├── start_app.ps1            Separate historical research API/dashboard
├── stop_app.ps1             Verified local-service shutdown
└── verify_project.ps1       Complete verification gate
```

## Reproducibility records

Each run stores:

- exact resolved YAML configuration;
- dataset and split-event fingerprints;
- feature version;
- seed, model, configured validation alert target, and threshold rule;
- Git revision and Python/package/platform snapshot;
- safe model checkpoint;
- every test score and threshold decision;
- alert artifacts and exploratory reconstructed alert sequences;
- event/path metrics, timing, and memory;
- SHA-256 validation manifest.

The reporting layer validates every source run before aggregation and writes results through a staging directory followed by an atomic rename. A partial report is never published as a complete `results/` folder.

## Important limitations

- This is offline research software, not a production intrusion-detection system.
- LANL is de-identified, historical, and not guaranteed to represent a modern enterprise.
- Red-team labels are sparse positives, not a claim that every unlabelled authentication is benign.
- LANL does not identify multiple attack families or complete attack paths.
- The laptop subset must be described as a subset; do not call it a full-dataset benchmark.
- Optional controlled-scenario assets have no generated production result and support no paper claim unless a separate future protocol is executed and validated.
- Configured validation alert targets change threshold-dependent metrics. Always report the target with precision/recall/F1.
- Neural results can vary across hardware and library versions; environment snapshots and per-seed rows are retained.

## Documentation

- [Dataset protocol](docs/dataset-protocol.md)
- [Experiment protocol](docs/experiment-protocol.md)
- [Results and paper-writing guide](docs/results-guide.md)
- [Troubleshooting](docs/troubleshooting.md)
- [BibTeX references](docs/references.bib)
- [Original supplied planning documents](docs/source/)

## Core references

- A. D. Kent, *Comprehensive, Multi-Source Cyber-Security Events*, Los Alamos National Laboratory, 2015.
- E. Rossi et al., *Temporal Graph Networks for Deep Learning on Dynamic Graphs*, ICML Workshop / arXiv:2006.10637, 2020.
- W. L. Hamilton, R. Ying, and J. Leskovec, *Inductive Representation Learning on Large Graphs*, NeurIPS 2017.
- F. T. Liu, K. M. Ting, and Z.-H. Zhou, *Isolation Forest*, ICDM 2008.

The official LANL page is <https://csr.lanl.gov/data/cyber1/>. Use `docs/references.bib` for the paper bibliography.

## Ethical use

This project uses public, de-identified research data. It is intended for defensive anomaly-detection research, mentor demonstrations, and reproducible academic evaluation. Do not present its output as attribution, proof of compromise, or a guarantee of attack detection.
A completely local, reproducible research prototype for detecting anomalous authentication edges and exploratorily reconstructing suspicious alert sequences. It compares a temporal graph neural network (TGN/TGNN) against Pair Rarity, Isolation Forest, GRU, and GraphSAGE under the same chronological protocol, then turns immutable run artifacts into paper-ready tables, figures, and an interactive replay dashboard.

The central research rule is simple: **the code never manufactures a TGNN win**. Every value in `results/` is regenerated from saved predictions. If a baseline wins, ties, or produces an inconclusive comparison, that result remains visible.

## Delivered paper-run snapshot

Numbers below are from a previous laptop subset. After changing
`configs/paper.yaml` (25,000 train events, 10 epochs), regenerate with
`.\run_project.ps1 -ForcePreprocess -SkipDownload` and quote only the new
`results/` package. Do not mix demo-page scores into the paper.

The completed LANL paper run uses dataset identity
`e947b9bfe983c75049f129a09dcdfda91dc194f505bbbd9fa4dffad3cbd726a8`,
three seeds, and alert targets of 10, 100, and 1,000 validation alerts per
million. It generated 72 validated immutable run artifacts. The primary ranking
metric is average precision (AP), because the evaluation set is highly
imbalanced.

| Method | Mean AP | Mean F1 at 1,000/M | Interpretation |
|---|---:|---:|---|
| TGN without edge features | 0.1822 | 0.0159 | Highest mean AP across all tested methods and ablations. |
| GRU | 0.1344 | 0.0224 | Strongest primary baseline and highest mean F1. |
| GraphSAGE | 0.0812 | 0.0000 | Static-graph baseline. |
| Base TGN | 0.0513 | 0.0028 | Did not beat GRU or GraphSAGE on mean AP. |
| Isolation Forest | 0.0308 | 0.0000 | Traditional-ML baseline. |
| Pair Rarity | 0.0304 | 0.0000 | Transparent frequency baseline. |

This supports a narrower and more defensible conclusion than “TGN always
wins”: the best temporal-graph variant produced the highest mean AP, while the
base TGN did not, indicating that the current edge-feature encoding is
harmful. The AP confidence intervals for the best variant and GRU overlap, so
the mean advantage is not presented as statistically conclusive. Exact
per-seed values, intervals, alert-budget behavior, and limitations are in
`results/`; do not replace them with the rounded snapshot above.

## What is included

- Official LANL `auth.txt.gz` and `redteam.txt.gz` acquisition with resumable downloads, disk checks, SHA-256 receipts, and no stored email address.
- Streaming parsing and exact red-team label joins without expanding the multi-gigabyte archive in place.
- Strict chronological train/validation/test partitions and equal-timestamp atomic scoring.
- Past-only authentication features with leakage audits.
- Five comparison methods: Pair Rarity, Isolation Forest, GRU, GraphSAGE, and TGN.
- Three TGN ablations: no time encoding, no memory, and no edge features.
- Event-level metrics, validation-only alert-budget thresholds, runtime/memory measurements, and seed variability.
- Directional, chronological suspicious-path reconstruction.
- Optional controlled-scenario code and fixtures for future standalone protocol work. The production experiment matrix does not run them or generate controlled-scenario metrics.
- Immutable, hash-validated run directories in `artifacts/runs/`.
- A deletable and fully regenerable `results/` package with CSV, Markdown, LaTeX, PNG, and PDF artifacts.
- A read-only FastAPI service and a responsive Next.js comparison/replay dashboard.
- Automated Python, TypeScript, API, regeneration, and real-browser tests.

## Research pipeline quick start (not the analyst app)

Open PowerShell in the repository root (the directory containing
`run_project.ps1`). No developer-specific path is required.

Generate or reuse experiments and rebuild all research results:

```powershell
.\run_project.ps1
```

To open the historical **research** dashboard, start its separate API and frontend. For a mentor demonstration of analyst work, use **Start-Tracepoint.cmd** instead.

```powershell
.\start_app.ps1 -OpenBrowser
```

If local execution policy blocks a script, use the process-scoped bypass form:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\run_project.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_app.ps1 -OpenBrowser
```

The local services are:

- Dashboard: `http://127.0.0.1:3000`
- Research API: `http://127.0.0.1:8000`
- API documentation: `http://127.0.0.1:8000/docs`

The dashboard reads saved artifacts. It does not inspect live network traffic and does not retrain models.

For the separate frozen-model streaming demo on Windows, see [trained authentication replay](docs/phase2/local-trained-prototype.md). It uses sanitized recorded events and a local journal, not live network traffic.

New to the project? Read **[docs/getting-started.md](docs/getting-started.md)** first. It explains why F1 can be 0, how the live dashboard works, and how to train on a GPU.

## The result-regeneration guarantee

`results/` is derived output. It can be deleted safely while the immutable runs remain in `artifacts/runs/`.

```powershell
Remove-Item -LiteralPath ".\results" -Recurse -Force
.\run_project.ps1 -ReuseArtifacts
```

The second command atomically rebuilds every required table, figure, summary, limitation note, and provenance hash. Running `./run_project.ps1` without `-ReuseArtifacts` also works: existing valid run IDs are checked and reused, while missing runs are computed.

Verify the rebuilt package:

```powershell
.\.venv\Scripts\python.exe scripts\build_results.py --output results --validate-only
```

## First-time setup or a fresh clone

Required software:

- Windows PowerShell 5.1 or PowerShell 7
- Git
- [`uv`](https://docs.astral.sh/uv/) for the project-local Python 3.11 environment
- Node.js 20 or newer and npm
- Google Chrome for the automated dashboard flow
- Approximately 20 GB of free disk for dependencies, archives, processed data, runs, and results

`run_project.ps1` creates `.venv/` with `uv sync --extra dev` and installs dashboard packages with `npm ci` when necessary.

The default download uses the institutional Imperial College mirror of the LANL
release and requires no account:

```powershell
.\run_project.ps1
```

To use LANL's token-protected origin instead, set the address only in the current
PowerShell process:

```powershell
$env:LANL_DOWNLOAD_EMAIL = "your-address@example.com"
.\run_project.ps1 -DownloadSource official-token
Remove-Item Env:LANL_DOWNLOAD_EMAIL
```

The address is sent only to LANL's token endpoint and is not written to a
configuration, log, receipt, result, or Git-tracked file. The default mirror
serves the same published archive contents from `lanl.ma.ic.ac.uk`. Large
downloads use bounded, independently validated byte ranges, persist a resume
manifest, compute SHA-256, and publish the archive only after atomic assembly.

## Main commands

### Full paper pipeline

```powershell
.\run_project.ps1 -Config configs\paper.yaml
```

Stages:

1. Check `uv`, Node, npm, free disk, configuration, and local dependencies.
2. Download official LANL archives only if required and absent.
3. Create or reuse deterministic processed Parquet partitions.
4. Create or validate each immutable model/seed/alert-budget run.
5. Atomically rebuild `results/`.
6. Validate required files and SHA-256 hashes.

Useful switches:

| Switch | Meaning |
|---|---|
| `-ReuseArtifacts` | Skip model execution and rebuild from existing immutable runs. |
| `-SkipDownload` | Require local input files and make no network download. |
| `-DownloadSource mirror` | Use the direct institutional mirror (default). |
| `-DownloadSource official-token` | Use LANL's token endpoint and process-only email. |
| `-ForcePreprocess` | Rebuild processed Parquet even if all required partitions exist. |
| `-Config configs\dev.yaml` | Run the tiny tracked fixture for a fast smoke test. |
| `-RunRoot <path>` | Write/read immutable runs at another path. Used by integration tests. |
| `-ResultsPath <path>` | Build results at another path. Used by integration tests. |

### Fast development run

```powershell
.\run_project.ps1 -Config configs\dev.yaml -SkipDownload
```

The development configuration proves the complete mechanics on a tiny fixture. Its numbers are **not research-paper evidence**.

### Start the optional paper-results viewer

```powershell
.\start_app.ps1
```

Optional parameters:

```powershell
.\start_app.ps1 -ApiPort 8100 -DashboardPort 3100 -OpenBrowser
```

Background process IDs and URLs are stored in `artifacts/app-processes.json`; service logs are in `artifacts/app-logs/`.
Startup refuses occupied ports and validates the complete results package before
serving. Stop only the recorded, command-line-verified project services with:

```powershell
.\stop_app.ps1
```

Execution-policy fallback:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop_app.ps1
```

### Verify everything

```powershell
.\verify_project.ps1
```

This runs Python tests, Ruff, mypy, result validation, TypeScript checks, Vitest, a production Next.js build, npm's high-severity audit gate, and a Chrome end-to-end replay test.

## Research protocol in one page

Authentication events are directed temporal edges:

```text
(source host) --[authentication at relative second t]--> (destination host)
```

For every equal-timestamp batch, all models must:

1. compute scores using only state from timestamps strictly earlier than `t`;
2. return one finite anomaly score in `[0, 1]` per edge;
3. update temporal state only after the whole batch has been scored.

The split is half-open and chronological:

```text
train:      [0, train_end)
validation: [train_end, validation_end)
test:       [validation_end, end)
```

- Training labels are stripped before model fitting.
- Validation labels are used only to select an alert threshold for the configured operational budget.
- Test labels are used only after replay to calculate metrics.
- Feature vocabularies and neural weights cannot change during test replay.
- Scores, thresholds, alerts, path edges, configuration, environment, timing, and hashes are saved per run.

The paper configuration retains up to 5,000 training events, 100,000 validation
events, and 50,000 test-context events, while always retaining every matched
and unambiguous published red-team event. These are explicit laptop-benchmark limits, not a claim
of evaluating every LANL authentication. For a fixed model and seed, the model is
fitted and replayed once; the 10/100/1000 alerts-per-million variants reuse that
frozen score ranking and differ only in the validation-selected threshold. Each
threshold variant still receives its own immutable, hash-validated run directory.

See [dataset protocol](docs/dataset-protocol.md) and [experiment protocol](docs/experiment-protocol.md) for the exact rules.

## Compared methods

| Method | Category | What it tests |
|---|---|---|
| Pair Rarity | Transparent historical baseline | Whether an infrequent directed host pair is enough. |
| Isolation Forest | Traditional unsupervised ML | Whether causal tabular features separate unusual events. |
| GRU | Sequential neural baseline | Whether an event sequence model captures enough temporal state without graph aggregation. |
| GraphSAGE | Static graph neural network | Whether learned neighbourhood aggregation helps without per-event temporal memory. |
| TGN/TGNN | Temporal graph neural network | Whether node memory, time encoding, edge messages, and temporal neighbourhood context improve ranking. |
| TGN no time | Ablation | Contribution of explicit time encoding. |
| TGN no memory | Ablation | Contribution of persistent memory-derived temporal state; memory-derived temporal-neighbour context is also removed. |
| TGN no edge features | Ablation | Contribution of authentication-edge features. |

All methods see the same selected events, feature version, temporal boundaries, seeds, and threshold protocol.

## Metrics and interpretation

Primary event metrics:

- Average precision (AP): primary ranking metric for rare red-team events.
- Precision, recall, and F1 at the validation-selected threshold.
- False alerts per million label-0 (unlabelled) test events. This denominator is not a claim that every label-0 event is confirmed benign.
- Detection delay in LANL-relative seconds.
- Wall-clock runtime and resident-memory delta.

LANL supplies red-team events but no complete multi-hop path truth. Production
path metrics are therefore explicitly unavailable. `paths.json` contains
unvalidated reconstructed alert sequences for exploratory inspection, not
measured controlled-scenario results. The optional scenario adapter and fixtures
are not invoked by `run_project.ps1`.

The published `redteam.txt.gz` contains repeated identical four-field rows. The
preprocessor normalizes these to unique event keys before the exact join and
records raw, unique, and duplicate label-row counts in
`subset_manifest.json`. A unique key must still match exactly one authentication
event to enter evaluation. Keys unmatched among eligible `LogOn` rows inside
the configured half-open horizon, and keys matching multiple indistinguishable
rows, are excluded from ground truth. Exact reconciliation counts are carried
into the dataset audit and `results/dataset_statistics.csv`.

For the downloaded official archives, the reconciliation is: 749 raw label
rows, 715 unique keys, 34 duplicate label rows, 700 exact-one matches, 14
unmatched keys, and one ambiguous key covering two authentication rows. A
separate exhaustive raw-archive diagnostic found no authentication row in
either orientation for those same 14 unmatched keys; the enforced production
invariant nevertheless remains scoped to eligible `LogOn` rows in the fixed
experiment horizon.

Seed aggregates report mean, sample standard deviation, min/max, and a deterministic bootstrap 95% confidence interval. A difference should not be described as meaningful merely because one mean is numerically larger; inspect seed spread and confidence intervals.

## `results/` contents

| Path | Intended paper use |
|---|---|
| `summary.md` / `summary.json` | Executive result summary and machine-readable values. |
| `dataset_statistics.csv` | Split/class counts plus raw archive SHA-256 provenance for the experimental setup section. |
| `per_seed/metrics.csv` | Raw seed-level evidence and variability analysis. |
| `tables/comparison.*` | Comprehensive machine/audit table with means, SDs, and confidence intervals. |
| `tables/paper_comparison.csv` | Compact five-model comparison for spreadsheet analysis. |
| `tables/paper_comparison.md` | Compact mentor-readable comparison table. |
| `tables/paper_comparison.tex` | Compact LaTeX table with mean ± SD cells. |
| `tables/path_metrics.csv` | Explicit unavailable-truth status plus exploratory reconstruction status for each run. |
| `figures/model_comparison.*` | Main performance comparison in PNG and PDF. |
| `figures/precision_recall.*` | Per-seed and mean precision-recall curves for the five primary models. |
| `figures/runtime_memory.*` | Runtime/memory trade-off. |
| `figures/tgn_ablation.*` | TGN component ablation. |
| `limitations.md` | Claim boundaries to carry into the paper. |
| `manifest.json` | Source run IDs, reporting seed, generation time, and artifact hashes. |

Read [results guide](docs/results-guide.md) before copying values into a paper.

## Dashboard workflow

The top half is comparison-first:

- select an immutable run;
- inspect dataset hash and configured validation alert target;
- compare metrics and seed variability;
- review runtime and memory trade-offs.

The replay workspace then lets you:

- play, pause, reset, and change replay speed;
- filter by host and minimum score;
- select exact event IDs from the time rail or alert table;
- inspect source, destination, score, threshold, label, and relative time;
- highlight exact ordered reconstructed alert-sequence edges on a directional Cytoscape graph.

Replay is bounded alert evidence: the dashboard requests at most 2,000
thresholded alerts in deterministic time order and displays a truncation note
when a run contains more. The event API defaults to 2,000 rows and enforces a
maximum of 5,000 after half-open time and `alerts_only` filters.

The FastAPI service is read-only. API contract tests check that endpoint calls leave run file hashes and modification times unchanged.

## Repository map

```text
MajorProject/
├── configs/                 Research and development configurations
├── contracts/examples/      Validated API contract examples
├── dashboard/               Next.js comparison and replay interface
├── data/
│   ├── fixtures/            Tiny tracked integration fixture
│   ├── raw/lanl/            Ignored official compressed archives
│   ├── processed/           Ignored deterministic Parquet partitions
│   └── scenarios/           Optional standalone controlled-scenario fixtures
├── docs/                    Protocols, references, design, and source guides
├── scripts/                 Python command-line stages
├── src/latmove_tgn/         Data, features, models, paths, evaluation, API, reporting
├── tests/                   Unit and integration tests
├── artifacts/runs/          Ignored immutable experiment runs
├── results/                 Regenerable paper-ready result package
├── run_project.ps1          Main end-to-end command
├── Start-Tracepoint.cmd     Local analyst console (no paper or results)
├── start_app.ps1            Separate historical research API/dashboard
├── stop_app.ps1             Verified local-service shutdown
└── verify_project.ps1       Complete verification gate
```

## Reproducibility records

Each run stores:

- exact resolved YAML configuration;
- dataset and split-event fingerprints;
- feature version;
- seed, model, configured validation alert target, and threshold rule;
- Git revision and Python/package/platform snapshot;
- safe model checkpoint;
- every test score and threshold decision;
- alert artifacts and exploratory reconstructed alert sequences;
- event/path metrics, timing, and memory;
- SHA-256 validation manifest.

The reporting layer validates every source run before aggregation and writes results through a staging directory followed by an atomic rename. A partial report is never published as a complete `results/` folder.

## Important limitations

- This is offline research software, not a production intrusion-detection system.
- LANL is de-identified, historical, and not guaranteed to represent a modern enterprise.
- Red-team labels are sparse positives, not a claim that every unlabelled authentication is benign.
- LANL does not identify multiple attack families or complete attack paths.
- The laptop subset must be described as a subset; do not call it a full-dataset benchmark.
- Optional controlled-scenario assets have no generated production result and support no paper claim unless a separate future protocol is executed and validated.
- Configured validation alert targets change threshold-dependent metrics. Always report the target with precision/recall/F1.
- Neural results can vary across hardware and library versions; environment snapshots and per-seed rows are retained.

## Documentation

- [Dataset protocol](docs/dataset-protocol.md)
- [Experiment protocol](docs/experiment-protocol.md)
- [Results and paper-writing guide](docs/results-guide.md)
- [Troubleshooting](docs/troubleshooting.md)
- [BibTeX references](docs/references.bib)
- [Original supplied planning documents](docs/source/)

## Core references

- A. D. Kent, *Comprehensive, Multi-Source Cyber-Security Events*, Los Alamos National Laboratory, 2015.
- E. Rossi et al., *Temporal Graph Networks for Deep Learning on Dynamic Graphs*, ICML Workshop / arXiv:2006.10637, 2020.
- W. L. Hamilton, R. Ying, and J. Leskovec, *Inductive Representation Learning on Large Graphs*, NeurIPS 2017.
- F. T. Liu, K. M. Ting, and Z.-H. Zhou, *Isolation Forest*, ICDM 2008.

The official LANL page is <https://csr.lanl.gov/data/cyber1/>. Use `docs/references.bib` for the paper bibliography.

## Ethical use

This project uses public, de-identified research data. It is intended for defensive anomaly-detection research, mentor demonstrations, and reproducible academic evaluation. Do not present its output as attribution, proof of compromise, or a guarantee of attack detection.
