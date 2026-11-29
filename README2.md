# README 2 — Codebase Map & Implementation Inventory

For the current **Tracepoint analyst application**, use [Start-Tracepoint.cmd](Start-Tracepoint.cmd) and the [operations architecture and walkthrough](docs/phase2/mentor-workbench.md). The dashboard and API described below are the separate historical research tools.

This document explains **what every folder contains** and **what has actually
been implemented**, folder by folder. It complements `README.md` (which covers
the research summary and how to run the pipeline).

Project: `latmove-tgn` v0.1.0 — a local, reproducible research prototype that
detects anomalous authentication edges (lateral movement) on the LANL dataset,
compares a temporal graph neural network (TGN) against baselines, reconstructs
suspicious alert paths, and serves everything through a read-only API plus an
interactive dashboard.

---

## Root level

| File | What it is |
|---|---|
| `README.md` | Research overview, paper-run results, protocols, quick start. |
| `README2.md` | This document — folder map and implementation inventory. |
| `pyproject.toml` | Python package definition (`latmove-tgn`), dependencies, pytest/ruff/mypy config. |
| `uv.lock` | Locked dependency versions for the `uv`-managed environment. |
| `.python-version` | Python version pin for `uv`. |
| `run_project.ps1` | Main end-to-end command: env setup → download → preprocess → run experiment matrix → build `/ validate `results/`. |
| `start_app.ps1` | Launches the FastAPI service (port 8000) and Next.js dashboard (port 3000), records process IDs. |
| `stop_app.ps1` | Stops only recorded, command-line-verified project services (safe shutdown). |
| `verify_project.ps1` | 8-gate verification: pytest, ruff, mypy, results validation, TS typecheck + Vitest, Next.js production build, npm audit, Playwright browser test. |
| `.gitignore` | Ignores `.venv/`, `data/raw/`, `data/processed/`, `artifacts/runs/`, `.next/`, caches, etc. |

---

## `configs/` — Research & development configurations

| File | What it is |
|---|---|
| `paper.yaml` | **Production LANL config.** Models: rarity, isolation_forest, gru, graphsage, tgn + 3 ablations. Seeds 42/43/44. Alert budgets 10/100/1000 per million. Split at 115200/147600 s, feature version `causal-case-control-v2`. |
| `dev.yaml` | Tiny fixture config (models: rarity, tgn) for a fast smoke test. Its numbers are **not** paper evidence. |
| `models/tgn.yaml` | TGN hyper-parameters (hidden dim 32, 20 epochs, time encoding/memory/edge features enabled). |
| `models/gru.yaml` | GRU baseline hyper-parameters. |
| `models/graphsage.yaml` | GraphSAGE baseline hyper-parameters. |
| `ablations/tgn_no_time.yaml` | TGN without time encoding. |
| `ablations/tgn_no_memory.yaml` | TGN without node memory. |
| `ablations/tgn_no_edge_features.yaml` | TGN without edge-feature encoding. |

---

## `src/latmove_tgn/` — the whole implementation (54 Python files)

### Top-level modules

| Module | What is implemented |
|---|---|
| `cli.py` | Typer CLI entry (`latmove-tgn`); currently exposes `version` only. The real commands live in `scripts/`. |
| `config.py` | Frozen, validated pydantic configuration models + YAML loading. Enforces ordered chronological splits, consistent hop bounds, etc. |
| `contracts.py` | Immutable shared records: `AuthEvent`, `EventBatch`, `AlertEdge`, `AlertThresholdRule`, `SuspiciousPath`, `RunManifest`, `DatasetManifest`, `AuditReport`, etc. |

### `data/` — LANL acquisition & preprocessing

| Module | What is implemented |
|---|---|
| `download.py` | Resumable, range-parallel downloads of the official LANL archives from the institutional mirror or LANL's token endpoint; SHA-256 receipts; no email persisted. |
| `lanl_parser.py` | Streaming parsers for `auth.txt.gz` and `redteam.txt.gz` without expanding the archives. |
| `labels.py` | Exact red-team label joining via the documented 4-field key; fails closed on ambiguity. |
| `reconciliation.py` | Provenance for matched/unmatched/ambiguous label keys (749 raw rows → 715 keys → 700 exact matches, 14 unmatched, 1 ambiguous in the paper run). |
| `splits.py` | Strict chronological half-open train/validation/test split + equal-timestamp atomic batching. |
| `identity.py` | Content-hash identity for processed datasets (source hash, Parquet bytes, config, feature version). |
| `preprocess.py` | Streaming subset preprocessing into deterministic Parquet partitions + `subset_manifest.json`. |
| `audit.py` | Fail-closed dataset audit: required columns, hashes, reconciliation consistency. |

### `datasets/` — dataset adapters

| Module | What is implemented |
|---|---|
| `base.py` | Minimal `DatasetAdapter` protocol (requires `ground_truth_paths()`). |
| `scenario_adapter.py` | Adapter for controlled scenario CSVs (technique/path labels). **Optional standalone asset only — not invoked by the production pipeline.** |

### `features/` — causal feature engineering

| Module | What is implemented |
|---|---|
| `causal_features.py` | Past-only authentication features (stale counts, recencies, failure rates, time, categorical IDs) with a `FeatureVocabulary`. Leakage-audited. |
| `message_encoder.py` | Small learned `nn.Module` projecting causal features into the shared hidden space (used for TGN edge messages). |

### `models/` — the five compared methods + ablations

| Module | What is implemented |
|---|---|
| `base.py` | The `EventScorer` protocol: score-before-observe. This contract prevents all information leakage — the core research rule. |
| `rarity.py` | Pair Rarity baseline: inverse of previous directed host-pair observation count. |
| `feature_models.py` | Isolation Forest baseline with validation-only calibration. |
| `gru.py` | GRU sequence baseline (no graph aggregation), with negative sampling. |
| `graphsage.py` | Static GraphSAGE link-prediction baseline (PyTorch-Geometric `SAGEConv`). |
| `tgn.py` | The full causal TGN: time encoding + node memory + edge messages + temporal neighbour context, with 3 ablation flags (`no_time` / `no_memory` / `no_edge_features`). |
| `registry.py` | `create_model` factory mapping config names to scorer instances. |

### `training/` — neural training support

| Module | What is implemented |
|---|---|
| `checkpoint.py` | Safe atomic PyTorch checkpoints, `weights_only=True` loading. |
| `negative_sampling.py` | Deterministic temporal negative sampling using only previously observed nodes (no future leakage). |
| `trainer.py` | Self-supervised training entry point shared by all neural models; returns a `TrainingReport`. |

### `evaluation/` — experiment protocol & metrics

| Module | What is implemented |
|---|---|
| `evaluator.py` | Leakage-safe experiment runner; `run_experiment` / `run_matrix` create immutable, hash-validated run directories. |
| `thresholds.py` | Validation-only alert-threshold selection from a budget (k-th largest validation score) with strict/inclusive semantics. |
| `event_metrics.py` | AP, precision/recall/F1, false alerts per million, detection delay in LANL seconds. |
| `path_metrics.py` | Path metrics only usable with complete scenario ground truth (explicitly unavailable for LANL). |
| `run_repository.py` | Immutable run validation (required file set + SHA-256 inventory). |
| `run_set.py` | Active run-set manifest binding which runs are allowed into a results build. |
| `environment.py` | Provenance: git revision, Python/package versions, device snapshot. |

### `paths/` — suspicious path reconstruction

| Module | What is implemented |
|---|---|
| `builder.py` | Bounded beam search over directionally connected, chronological alert edges (hops 2–5, max time gap). |
| `scoring.py` | Transparent path score aggregations (geometric mean, arithmetic mean, max). |
| `explanations.py` | Non-attention explanation reasons (`new_host_pair`, `elevated_fan_out`, `rapid_repeat`). |

### `reporting/` — paper-ready output

| Module | What is implemented |
|---|---|
| `aggregate.py` | Aggregates immutable runs and atomically builds the whole `results/` package (staging + rename, never a partial publish). |
| `tables.py` | Consistent CSV / Markdown / LaTeX research tables. |
| `figures.py` | Deterministic figures: model comparison, precision-recall, runtime/memory, TGN ablation (PNG + PDF). |
| `summary.py` | Evidence-derived `summary.md` / `summary.json` with leader selection (primary budget only). |
| `validate.py` | Results package completeness + SHA-256 validation. |

### `api/` — read-only research API

| Module | What is implemented |
|---|---|
| `app.py` | FastAPI factory (`create_app`), CORS, `/health`. |
| `routes.py` | Endpoints: `/api/v1/runs`, `/runs/{id}/summary`, `/runs/{id}/events`, `/runs/{id}/paths`, `/results/comparison`. Read-only — contract tests verify hashes/timestamps unchanged. |
| `repository.py` | Read-only artifact repository; refuses unvalidated or tampered runs/results. |
| `schemas.py` | Zod-mirrored response schemas (`RunInfo`, `RunSummary`, `EventRecord`, `PathRecord`, …). |

---

## `scripts/` — researcher CLI stages

| Script | What it does |
|---|---|
| `download_lanl.py` | Download official LANL archives (mirror or token source). |
| `preprocess_lanl.py` | Build deterministic Parquet partitions from LANL or fixture data. |
| `audit_dataset.py` | Audit a processed dataset; exits non-zero on integrity violations. |
| `run_experiments.py` | Execute the full configured matrix (models × seeds × budgets × ablations) into `artifacts/runs/`. |
| `train_model.py` | Train/evaluate/save a single immutable run (one model/seed/budget). |
| `evaluate_run.py` | Validate that a saved run is complete and internally consistent. |
| `build_results.py` | Build `results/` from runs (or `--validate-only` the existing package). |

---

## `tests/` — full test suite

| Folder | What is tested |
|---|---|
| `tests/unit/` | Everything, layer by layer: contracts, config, parsers, split logic, label joining, downloads (respx), thresholds, metrics, causal features (no future leakage), model contracts (score-before-observe), TGN memory/ablations, all baselines, path builder/scoring/explanations, reporting aggregates (bootstrap CIs), negative sampling. |
| `tests/integration/` | End-to-end: synthetic pipeline, experiment protocol label isolation, deterministic preprocessing + tamper detection, immutable run artifacts + budget reuse, checkpoint replay determinism, results regeneration identity, API contract (read-only), PowerShell script behavior (ports, process identity). |
| `tests/data_quality/` | Dataset audit: fixture passes, reconciliation inconsistencies rejected. |

---

## `dashboard/` — Next.js comparison & replay interface

| Path | What is implemented |
|---|---|
| `app/` | App-router pages: home (dashboard shell) + deep-linkable `/runs/[runId]`. |
| `components/` | `DashboardShell`, `RunSelector`, `MetricCards`, `ComparisonTable`, `ResultCharts`, `EventTimeline`, `AlertTable`, `EvidencePanel`, `NetworkGraph` (directional Cytoscape replay graph), `ReplayControls` (play/pause/speed/filter). |
| `lib/` | Zod-validated API client, contract schemas mirroring the FastAPI schemas, event-window query builder, selection state. |
| `e2e/` | Playwright real-browser replay test. |
| `components/__tests__/`, `lib/__tests__/` | Vitest unit tests (comparison table, replay controls, API client, time queries). |

---

## `contracts/` — validated API examples

| Path | What it is |
|---|---|
| `contracts/examples/attack-path.json` | Example `SuspiciousPath` payload (path_id, event_ids, nodes, score, aggregation, edges) used as a contract reference. |

---

## `data/` — inputs

| Path | What it is |
|---|---|
| `data/fixtures/` | **Tracked** tiny fixture (`auth_small.txt`, `redteam_small.txt`) for `dev.yaml` and tests. |
| `data/scenarios/` | **Optional** standalone controlled-scenario fixture (`controlled_auth.csv` with 3-hop RDP/SMB/WinRM scenarios). Used only by adapter tests, never by the production matrix. |
| `data/raw/` | **Git-ignored** official `auth.txt.gz` (~7.6 GB) + `redteam.txt.gz` + download receipt. |
| `data/processed/` | **Git-ignored** deterministic Parquet partitions (`train/validation/test.parquet`) + `subset_manifest.json`. |

---

## `artifacts/` — immutable experiment output (git-ignored)

| Path | What it is |
|---|---|
| `artifacts/runs/` | 72 immutable run directories named `<model>-s<seed>-b<budget>-<hash>` (8 methods × 3 seeds × 3 budgets), each with scores, thresholds, alerts, paths, metrics, environment, hashes. Plus `paper-active-run-set.json` binding the valid set. |
| `artifacts/app-processes.json` | Records started API/dashboard process IDs (used by `stop_app.ps1`). |
| `artifacts/app-logs/` | Service logs from `start_app.ps1`. |
| `artifacts/verification/` | Paper audit records: zip-integrity check, red-team matching diagnostics, run logs, regeneration proof. |

---

## `results/` — regenerable paper-ready package

| Path | What it is |
|---|---|
| `summary.md` / `summary.json` | Executive summary + machine-readable values. |
| `dataset_statistics.csv` | Split/class counts + archive SHA-256 provenance. |
| `per_seed/metrics.csv` | Seed-level evidence (mean, SD, bootstrap 95% CI). |
| `tables/comparison.*`, `tables/paper_comparison.*` | Full and compact comparison tables (CSV / MD / LaTeX). |
| `tables/path_metrics.csv` | Path-metric availability + exploratory reconstruction status. |
| `figures/model_comparison.*`, `figures/precision_recall.*`, `figures/runtime_memory.*`, `figures/tgn_ablation.*` | Paper figures in PNG + PDF. |
| `limitations.md`, `manifest.json` | Claim boundaries + provenance (source runs, hashes). |

Deleting and rebuilding is safe: `Remove-Item .\results -Recurse -Force` then `.\run_project.ps1 -ReuseArtifacts` regenerates it identically.

---

## `docs/` — documentation

| Path | What it is |
|---|---|
| `dataset-protocol.md` | Exact LANL data rules and scope. |
| `experiment-protocol.md` | Experiment design and the anti-leakage model contract. |
| `results-guide.md` | How to validate and quote results in a paper. |
| `troubleshooting.md` | Environment/setup fixes. |
| `references.bib` | BibTeX bibliography. |
| `source/` | Original supplied planning documents (historical). |
| `design/` | Dashboard concept images. |
| `superpowers/` | Historical specs/plans (marked as not-delivered scope where relevant). |

---

## End-to-end pipeline (what is actually implemented)

```text
download_lanl.py        official LANL archives (resumable, SHA-256 receipt)
        │
preprocess_lanl.py      streaming parse → exact label join → deterministic Parquet + manifest
        │
audit_dataset.py        fail-closed integrity audit (columns, hashes, reconciliation)
        │
run_experiments.py      8 methods (5 models + 3 TGN ablations) × 3 seeds × 3 alert budgets
        │               = 72 immutable, hash-validated run directories
        │
build_results.py        aggregates runs → results/ (tables, figures, summary, manifest)
        │
FastAPI (read-only)  ⇄  Next.js dashboard (comparison tables, PR curves,
                         event timeline, replay graph, alert table)
```

The central invariant, enforced by `models/base.py` and the experiment
protocol, is: **every model scores an event batch using only state from
strictly earlier timestamps, then updates state after the whole batch** — the
code never manufactures a TGN win.
