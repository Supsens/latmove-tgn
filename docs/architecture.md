# Architecture & Design — Lateral-Movement Detection with Temporal Graphs

> **Purpose:** Design-review document. Explains *what every piece is*, *how data flows*, *what technology choices were made and why*, and *how TGN/TGAT/TGNN ideas fit together* for the LANL + AuthChain system. Intended audience: design reviewers, viva examiners, and future contributors.
>
> **Scope lock:** Covers the system as built at `docs/source/2026-08-11-tgnn-lateral-movement.md` + STAR-TGN (`src/latmove_tgn/models/star_tgn.py`) and AuthChain benchmark (`src/latmove_tgn/datasets/authchain.py`). See "Deferred scope" for what is explicitly out-of-scope.
>
> **Related docs:** [Dataset](dataset-protocol.md) · [Experiment](experiment-protocol.md) · [Results](results-guide.md) · [AuthChain manuscript](manuscript/main.tex) · [Project overview](../README.md) · [Repository map](repository-map.md).

---

## Table of contents

1. [System at a glance](#1-system-at-a-glance)
2. [High-level architecture (C4 L1/L2)](#2-high-level-architecture)
3. [Data & temporal correctness — the core invariant](#3-data--temporal-correctness)
4. [Technology stack & rationale](#4-technology-stack--rationale)
5. [TGN family — TGN vs TGAT vs TGNN vs STAR-TGN](#5-tgn-family)
6. [Feature engineering (causal, past-only)](#6-feature-engineering)
7. [Training — negative sampling & optimisation](#7-training)
8. [Evaluation — thresholds, metrics, path handling](#8-evaluation)
9. [Reproducibility — immutable runs & results package](#9-reproducibility)
10. [API & Dashboard](#10-api--dashboard)
11. [AuthChain — held-out-technique benchmark](#11-authchain-benchmark)
12. [Deployment & operations view](#12-deployment--operations)
13. [Deferred scope & roadmap to SOTA](#13-deferred-scope--roadmap)
14. [Design decisions (ADRs in brief)](#14-design-decisions)
15. [References](#15-references)
16. [Appendix — diagram source notes](#16-appendix)

---

## 1. System at a glance

The product is a **reproducible research prototype**, not a live IDS product. It:

* **Learns normal host-to-host authentication behaviour** from the public LANL corpus (`auth.txt.gz` ~7.6 GB + `redteam.txt.gz`).
* **Scores every directed authentication edge** `(source_host → destination_host, t)` for how anomalous it is.
* **Joins suspicious edges** into time-ordered, directionally-connected paths.
* **Compares five model families** under one strict chronological protocol (Pair Rarity, Isolation Forest, GRU, GraphSAGE, TGN + 3 ablations; STAR-TGN + 4 ablations on AuthChain).
* **Persists every score, threshold, path, and environment hash** into immutable run artifacts, then atomically builds a hash-validated `results/` package of tables/figures/manifests.
* **Serves saved artifacts** via a read-only FastAPI and a Next.js replay/dashboard — the UI never trains or sniffs live traffic.

### End-to-end pipeline (what `run_project.ps1` does)

```mermaid
flowchart LR
  A[LANL archives\nlanl.ma.ic.ac.uk\nor LANL token endpoint] --> B[download_lanl.py\nresumable ranges\nSHA-256 receipt]
  B --> C[preprocess_lanl.py\nstream parse → exact label join\npast-only features\nParquet partitions]
  C --> D[audit_dataset.py\nfail-closed invariants]
  D --> E[run_experiments.py\n8 methods × 3 seeds × 3 budgets\n= 72 immutable runs\nartifacts/runs/]
  E --> F[build_results.py\naggregate → tables/figures/summary.md\nmanifest.json]
  F --> G[FastAPI\nread-only over artifacts+results]
  G --> H[Next.js Dashboard\ncomparison + replay + scenario view]
```

Seven stages inside `run_project.ps1` (1 prerequisites, 2 deps, 3 data check, 4 preprocess, 5 experiment matrix, 6 rebuild `results/`, 7 validate hashes).

---

## 2. High-level architecture

### 2.1 Context diagram (C4 L1)

```mermaid
flowchart TB
  Researcher([Researcher / Reviewer])
  Dev([Developer])
  LANL[(LANL archives\nMirror + token origin)]
  ArtifactStore[(Immutable Artifacts\nParquet + run dirs + results)]

  Researcher --> Dashboard
  Dev --> Scripts
  Scripts --> LANL
  Scripts --> ArtifactStore
  Dashboard --> API
  API --> ArtifactStore

  subgraph System["latmove-tgn system boundary"]
    Scripts["Scripts & Pipeline\nrun_project.ps1 /\npreprocess / train / evaluate"]
    API["FastAPI (read-only)\nsrc/latmove_tgn/api/"]
    Dashboard["Next.js Dashboard\ndashboard/"]
  end

  classDef boundary fill:#f3f4f6,stroke:#9ca3af,stroke-dasharray: 6 4;
  class System boundary
```

*The system has no live network tap.* Both "live" and "research" views replay saved events deterministically.

### 2.2 Container diagram (C4 L2)

```mermaid
flowchart TB
  subgraph Host["Single developer / review machine (Windows 11 + WSL-ready)"]
    subgraph Python["Python 3.11 (.venv, uv)"]
      Preprocess["data.*\nlanl_parser / labels / splits / preprocess / audit / identity"]
      Features["features.*\nCausalFeatureState / MessageEncoder"]
      Models["models.*\nrarity / feature_models / gru / graphsage / tgn / star_tgn / registry"]
      Training["training.*\nnegative_sampling / trainer / checkpoint / device"]
      Evaluation["evaluation.*\nevaluator / thresholds / event_metrics / path_metrics / run_repository / scenario_benchmark"]
      Reporting["reporting.*\naggregate / tables / figures / summary / validate"]
      API["api.*\nFastAPI app / routes / repository / schemas"]
    end
    subgraph Node["Node.js 20+ (dashboard)"]
      Dashboard["Next.js 16 (App Router)\nCytoscape (graph) · Recharts (charts) · TanStack Query · Zod · Vitest/Playwright"]
    end
    Parquet[(data/processed/\ntrain/validation/test.parquet\n+ subset_manifest.json)]
    Runs[(artifacts/runs/\n72 LANL runs + scenario-runs/)]
    Results[(results/\ntables / figures / per_seed / manifest.json)]
    Raw[(data/raw/lanl/\nauth.txt.gz + redteam.txt.gz)]
  end

  Raw --> Preprocess --> Parquet --> Evaluation --> Runs --> Reporting --> Results
  Features --> Models --> Training --> Evaluation
  Parquet --> Features
  Runs --> API --> Dashboard
  Results --> Dashboard
  Results --> API
```

### 2.3 Code map (where things live)

| Path | Responsibility | Key invariant |
|---|---|---|
| `src/latmove_tgn/contracts.py` | Immutable records: `AuthEvent`, `EventBatch`, `AlertEdge`, `SuspiciousPath`, `GroundTruthPath`, `RunManifest` | `EventBatch` ties one timestamp; `SuspiciousPath` enforces `dst==next.src && t1<t2` |
| `src/latmove_tgn/config.py` + `configs/paper.yaml` | Validated `AppConfig` (Pydantic frozen, `extra=forbid`) | Split order `train_end < validation_end`, hop bounds, budgets `1..1e6` |
| `src/latmove_tgn/data/*` | Acquisition, parsing, exact label join, splits, deterministic subset, audits | No future leakage; `subset_manifest.json` binds bytes→config hash |
| `src/latmove_tgn/features/*` | Past-only `CausalFeatureState` + `MessageEncoder` | `transform` before `observe` per `EventBatch` |
| `src/latmove_tgn/models/*` | 5 families + ablations + STAR-TGN, via `EventScorer` protocol | Identical `score_before_observe / observe` contract |
| `src/latmove_tgn/evaluation/*` | Leakage-safe protocol, threshold selection, metrics, run validation | Weights frozen during test replay (fingerprint check) |
| `src/latmove_tgn/paths/*` | Beam search path builder + geometric/arithmetic/max scoring | Cycle-safe, bounded hops/gap, beam-pruned, maximal-deduped |
| `src/latmove_tgn/reporting/*` | `build_results.py` staging→atomic rename, bootstrap CIs, figures | Never publishes partial `results/` |
| `src/latmove_tgn/api/*` | Read-only FastAPI over validated artifacts | `validate_run` + `validate_results` gate every read |
| `dashboard/*` | Next.js comparison/replay/scenario UI, Zod schemas, SSE stream | API parity schemas `dashboard/lib/contracts.ts` ↔ `api/schemas.py` |
| `scripts/*` | CLI stages `download_lanl → preprocess_lanl → audit → run_experiments → build_results` | `run_project.ps1` orchestrates with resume manifests + hash receipts |
| `artifacts/runs/` , `results/` | Immutable run dirs (`72` paper runs), scenario runs, regenerable result package | Stale/invalid runs fail closed (never overwritten silently) |

---

## 3. Data & temporal correctness

This is the **most reviewable property** of the system. Everything else is honest only if this holds.

### 3.1 LANL labeling & reconciliation

* Schema: each `auth.txt.gz` line has 9 CSV fields — `time, source_user, dest_user, source_computer, dest_computer, auth_type, logon_type, orientation, success` (`src/latmove_tgn/data/lanl_parser.py:36`). Only `orientation == "LogOn"` enters evaluation; others skipped.
* Red-team key: `(time, source_user, source_computer, dest_computer)` — 4-field exact join (`src/latmove_tgn/data/labels.py`). No fuzzy windows.
* Dedup: published file has repeated identical 4-field rows → normalized to unique keys (paper run: **749 raw → 715 keys, 34 duplicates**, `results/dataset_statistics.csv`). Recorded in `RedTeamKeyReport` and `subset_manifest.json`.
* Join policy `RECONCILIATION_POLICY` (`src/latmove_tgn/data/reconciliation.py`): evaluate only keys with **exactly one** eligible `LogOn` match inside `[0, end_time)`. Unmatched (14) and ambiguous (`1` key covering `2` rows) are **excluded** before feature state, with counts carried to audit and `results/dataset_statistics.csv`.

### 3.2 Chronological subset & splits

```mermaid
flowchart LR
  RawAuth["auth.txt.gz\nall LogOn events\nchronological stream"] --> Sel{"Selection\ncase-control + stride"}
  RedKeys["redteam.txt.gz\n715 unique keys"] --> Sel
  Sel -->|retain every exact-1 match\nlabel=1| KEPT1["Positives (always)"]
  Sel -->|label=0 ∧ event_id % benign_stride==0\n∧ benign cap per split| KEPT0["Benign controls (capped)"]
  KEPT1 & KEPT0 --> Chrono["Deterministic,\ncausal-ordered stream\nfeature_state past-only"]
  Chrono --> Split{"Half-open split\nby timestamp"}
  Split -->|t < train_end| Train[train.parquet]
  Split -->|train_end ≤ t < validation_end| Valid[validation.parquet]
  Split -->|t ≥ validation_end| Test[test.parquet]
```

* `configs/paper.yaml`: `train_end 115200`, `validation_end 147600`, `end_time 2560648`, `benign_stride 30`, caps `25000 / 100k / 100k` (regenerated artifact uses `5000 / 100k / 50k` with provenance in `results/manifest.json:evaluation_scope`). Deterministic enriched **case-control**, not prevalence-preserving.
* Equal-timestamp batching `src/latmove_tgn/data/splits.py:22` `group_atomic_batches` — a second never splits across partitions; `preprocess` computes causal features over the exact selected chronological stream so omitted events cannot influence retained rows (`docs/dataset-protocol.md:95`).

### 3.3 The score-before-observe invariant

```mermaid
sequenceDiagram
  participant B as Batch at time t
  participant F as CausalFeatureState
  participant M as EventScorer (TGN/GRU/…)
  participant E as Evaluator
  Note over F,M: For every timestamp t, in order:
  B->>F: transform(B)  (read past-only state)
  B->>M: score_before_observe(ModelBatch)
  Note over M: must use only state from < t
  E->>E: collect scores for t
  B->>F: observe(B)    (advance counters / vocab)
  B->>M: observe(B)    (advance memory / neighbors)
  Note over F,M: t becomes visible only now
```

Enforced by `src/latmove_tgn/models/base.py:49` `replay_batches` and tested by `tests/unit/features/test_causal_features.py` + `tests/integration/test_checkpoint_replay.py` (future events cannot change prefix scores, same-time events share parent state, test labels cannot change scores).

---

## 4. Technology stack & rationale

| Layer | Choice | Why it was chosen over alternatives |
|---|---|---|
| **Package / env** | `uv` + `pyproject.toml` (`hatchling`), `.venv` | Fast, lockfile `uv.lock`, Python 3.11 pin `.python-version`; replaces bare `pip`/`poetry` for reproducible dev env (`run_project.ps1:65`) |
| **Dataframe / IO** | `polars` + `pyarrow` + `duckdb` | Columnar, zero-copy, streaming; Polars partitions sorted `["timestamp","event_id"]` (`src/latmove_tgn/evaluation/evaluator.py:179`); DuckDB not yet load-bearing but available for ad-hoc joins |
| **Schemas / config** | `pydantic` + `pyyaml` | Frozen strict `AppConfig` with validators; YAML is human-reviewable (reviewers can diff `configs/paper.yaml`) |
| **ML — tabular** | `scikit-learn` (Isolation Forest) | Standard unsupervised baseline, validation-only calibration avoids test leakage |
| **ML — neural** | `torch` 2.7 + `torch-geometric` 2.6 + `xgboost` 3.0 | TGN/GRU/GraphSAGE all PyTorch; PyG provides `SAGEConv` (`graphsage.py:13`); XGBoost available (not yet LANL-evaluated; scenario-only per plan) |
| **API** | `fastapi` + `uvicorn` | Pydantic-native validation, OpenAPI ` /docs`, SSE streaming `api/routes.py:79` |
| **Dashboard** | `next` 16 (App Router, webpack), `react` 19, `cytoscape` 3.33, `recharts` 3.2, `@tanstack/react-query` 5.90, `zod` 4.1 | Cytoscape for directed replay graphs, Recharts for metric charts, Zod mirrors `api/schemas.py` for contract parity (`dashboard/lib/contracts.ts`) |
| **Testing** | `pytest` + `pytest-cov/timeout`, `respx` (HTTP mock), `ruff` + `mypy --strict`, `vitest` + `playwright` | Unit (contracts/config/parsers/splits/metrics/models), integration (synthetic pipeline, experiment protocol, tamper detection, checkpoint determinism, API read-only, PS port identity) |
| **Orchestration** | PowerShell `run_project.ps1` (7 stages) + `start_app.ps1`/`stop_app.ps1`/`verify_project.ps1` | Windows-native, bypass-aware `verify_project.ps1:5`; records PIDs in `artifacts/app-processes.json`, logs in `artifacts/app-logs/` |

### Platform note

Windows 11 + PowerShell 5.1/7 is the native host; WSL is not required. CUDA auto-detected via `src/latmove_tgn/training/device.py:resolve_torch_device("auto")` and persisted in `artifacts/runs/*/environment.json` + `results/manifest.json:observed_devices`.

---

## 5. TGN family

This section is the **design-review core**: reviewers often ask "is your TGN really TGAT/TGNN, and what is STAR-TGN?"

### 5.1 Background (one paragraph)

* **TGN** (Rossi et al. 2020): per-node memory + time encoding + message passing on a continuous-time dynamic graph; state updates *after* scoring.
* **TGAT** (Xu et al. 2020): temporal graph attention — neighbour aggregation is *attention-weighted* by time-delta and features, not mean pooling.
* **TGNN** is an umbrella term; in this codebase **TGN** is the base (`src/latmove_tgn/models/tgn.py`), **TGAT-like** behaviour only appears in **STAR-TGN's TPA** (temporal path attention).

### 5.2 Base TGN — what is implemented (`src/latmove_tgn/models/tgn.py`)

```mermaid
flowchart TB
  subgraph PerBatch["Per equal-timestamp batch (score_before_observe)"]
    F["Causal features\n11 dims → MessageEncoder\nLinear(11,32)→ReLU→Linear(32,32)"]
    S["source_memory\nGRUCell state per host"]
    D["destination_memory\nGRUCell state per host"]
    T["time encoding\nlog1p(delta)→Linear(1,32)→cos"]
    N["neighbour context\nmean(memory[recent ≤10 neighbors])\nzeroed if use_memory=false"]
    Cat["concat [src ‖ dst ‖ time ‖ edge ‖ neighbour]\nsize 5*32"]
    Pred["predictor\nLinear(5*32,32)→ReLU→Linear(32,1)\n=logit(normal)"]
    Sig["sigmoid → anomaly = 1 - p(normal)"]
    F --> Cat
    S --> Cat
    D --> Cat
    T --> Cat
    N --> Cat
    Cat --> Pred --> Sig
  end
  subgraph PerBatchUpdate["observe (after batch scored)"]
    Msg["message = Tanh(Linear(4*32,32)\n[edge,src_mem,dst_mem,time])"]
    Upd["GRUCell(message, mem)\nper host, mean if multiple edges\naffect same host at t"]
  end
  Sig -.-> Msg --> Upd
```

* `hidden_dim 32`, `epochs 10` (paper), `neighbor_limit 10` (`src/latmove_tgn/models/tgn.py:99`).
* **Not TGAT**: neighbour aggregation is plain mean — `tgn.py:257-268`. No multi-head attention.
* Three ablations via flags: `tgn_no_time` (`use_time_encoding=false` → zero time matrix), `tgn_no_memory` (zero memory + zero neighbour), `tgn_no_edge_features` (zero edge matrix) — `src/latmove_tgn/models/registry.py:31-48`.

### 5.3 GRU baseline — what it *lacks* (`src/latmove_tgn/models/gru.py`)

Per-source `GRUCell(32→32)` over `(feature_proj + node_embedding[source])` vs destination embedding, dot-product link logit `/√hidden`. **No graph aggregation** — strictly sequential, so it isolates whether graph neighbourhood helps.

### 5.4 GraphSAGE baseline — what it *lacks* (`src/latmove_tgn/models/graphsage.py`)

`Embedding(32) → SAGEConv → ReLU → SAGEConv` on the *accumulated training graph* (`edge_index` includes reverse edges), static link predictor, **no per-event temporal state** (`observe` is no-op `graphsage.py:215`). Tests whether graph structure without time suffices.

### 5.5 STAR-TGN — TGN + TGAT/TGNN mixture (`src/latmove_tgn/models/star_tgn.py`)

Four ablatable modules distinguish STAR-TGN from the base TGN:

```mermaid
flowchart TB
  subgraph STARPerBatch["STAR-TGN score_before_observe"]
    direction LR
    subgraph Heads["5 parallel heads"]
      E2["edge_encoder\nLinear(11,32)→LayerNorm→ReLU→Linear(32,32)\nwith TIM mask p=0.5 on auth_type/logon_type\n(src/star_tgn.py:419)"]
      Ti["time_encoder\nlog1p(delta)→Linear→cos\n(same as TGN)"]
      Ro["RSE — role/structure encoder\nbucket(out_degree)+bucket(in_degree) → 16 codes\n→ Embedding(16,32)"]
      Pa["TPA — temporal path attention\nattention over recent neighbours\nkeyed by (log1p(recency)/10, decayed_risk, role/15)\n→ weighted mean memory"]
      Ri["RPS — risk propagation state\ndeterministic taint per host\nnovelty-seeded, propagated hops,\nexp decay τ=1800s → risk_projection(3,32)+risk_head(3,1)"]
    end
    Cat2["concat [mem_src ‖ mem_dst ‖ time ‖ edge ‖ path_ctx ‖ role_src ‖ role_dst ‖ risk_ctx]\nsize 8*32"]
    Pred2["predictor\nLinear(8*32,32)→LayerNorm→ReLU→Linear(32,1)\n+ risk logit"]
    Heads --> Cat2 --> Pred2
  end
  subgraph STARUpdate["observe"]
    Msg2["messages + GRUCell\n(same as TGN, mask-free)"]
    RiskUpd["risk update\nsource_risk decayed → dest propagated\nnovelty*1.0 + 0.9*source_risk, clipped [0,1]"]
    Msg2 --> RiskUpd
  end
```

* **RPS** — purely deterministic, label-free, persisted per run as `risk_trail.json` for explainability (why an alert fired). The dashboard replays it.
* **RSE** — coarse structural role (16 codes) so model reasons about graph position without host-name heuristics.
* **TPA** — this **is the TGAT-like attention**; it replaces mean pooling with `softmax( MLP(3) )` over recent neighbours.
* **TIM** — technique-invariant masking (`p=0.5`) hides technique-identifying columns during training to force generalisation.
* Ablations `star_tgn_no_{rps,rse,tpa,tim}` (`src/latmove_tgn/models/registry.py:49-57`).

| System | Time | Memory | Neighbour ctx | Edge | TGAT? |
|---|---|---|---|---|---|
| TGN (base) | `cos(Linear(log1p(Δ)))` | `GRUCell(32)` | mean | `MessageEncoder 11→32` | **No** |
| STAR-TGN | same + LayerNorm | same | **TPA attention** | same + TIM | **Yes (via TPA)** |
| GraphSAGE | none | none | static `SAGEConv` | none | No |
| GRU | implicit in `GRUCell` | per-source only | none | feature proj + embed | No |

> **Review note:** Base TGN winning ablation is `tgn_no_edge_features` (AP 0.199 vs base 0.091 vs GRU 0.107 `results/summary.md:7`). This tells you the current 11-feature edge projection is harmful — LayerNorm + residual is the next fix (see §13).

---

## 6. Feature engineering

### 6.1 Causal (past-only) features (`src/latmove_tgn/features/causal_features.py`)

11 features per edge (`FEATURE_NAMES`), all computed from *strictly earlier* batches:

| Feature | Definition | Window |
|---|---|---|
| `pair_count` | how many times `src→dst` seen before | all time |
| `source_recency` / `destination_recency` / `pair_recency` | `t - last_seen`, `-1` if never | — |
| `source_fan_out` / `destination_fan_in` | distinct peers in last window | 3600 s |
| `source_failure_rate` | `failures/total` for source | all time |
| `authentication_type_id` / `logon_type_id` | training-fit vocab indices | vocab frozen at train |
| `self_loop` | `src==dst ? 1 : 0` | — |
| `current_failure` | `success ? 0 : 1` (current edge) | — |

* `FeatureVocabulary.fit` over training LogOn rows only (`src/latmove_tgn/data/preprocess.py:46`). Unseen categories → `0`.
* State advances only in `CausalFeatureState.observe` *after* the whole equal-timestamp batch `src/latmove_tgn/data/preprocess.py:190`. Counters/deques evict < `cutoff = t - 3600`.

### 6.2 Message encoder

`MessageEncoder: Linear(feature_dim, hidden) → ReLU → Linear(hidden, hidden)` (`src/latmove_tgn/features/message_encoder.py:8`). STAR-TGN variant uses `LayerNorm+ReLU` (`src/latmove_tgn/models/star_tgn.py:74`). This is the component indicated as harmful in ablations.

---

## 7. Training

### 7.1 Leakage-safe experiment protocol (`src/latmove_tgn/evaluation/evaluator.py:121`)

```mermaid
flowchart TB
  L["Load Parquet partitions\n→ ModelBatch batches\n(sorted timestamp, event_id)\npast-only features already baked in"]
  L --> Strip["Strip labels from\ntrain/valid/test batches\n(_without_labels)"]
  Strip --> Fit["Fit on train only\nTGN/GRU/GraphSAGE optimizer\nAdam lr=0.01"]
  Fit --> Reset1["reset_state()"]
  Reset1 --> ReplayTrain["observe all clean train batches\n(rebuild temporal context)"]
  ReplayTrain --> ValScore["replay_batches(valid)\n→ validation_scores\n(score_before_observe loop)"]
  ValScore --> Thresh["select_threshold_for_alert_budget\nk-th largest valid score\n→ AlertThresholdRule\n(inclusive/strict)"]
  Thresh --> Save["save checkpoint\n(assert fingerprint)\n→ scores/test replay → metrics"]
```

* Negative sampling `src/latmove_tgn/training/negative_sampling.py:8`: destinations drawn only from **past-observed nodes** that are not the true destination, not a self-loop, and not a historically observed `src→node` edge. Batch visibility is atomic (edges become visible only after negatives for whole batch drawn).
* TGN/GRU training `src/latmove_tgn/models/tgn.py:319` + `src/latmove_tgn/models/gru.py:175`: `BCE(positive_logits,1) + BCE(negative_logits,0)` with windowed `backward(mean(32 losses))` + `optimizer.step()` + `_detach_memory()` to avoid BPTT blowup. GraphSAGE `src/latmove_tgn/models/graphsage.py:102` is non-temporal batch link prediction over accumulated `edge_index`.
* Checkpoint `src/latmove_tgn/training/checkpoint.py:8`: atomic `.tmp→replace`, `weights_only=True` load.
* **Threshold reuse trick** `src/latmove_tgn/evaluation/evaluator.py:533`: each `model×seed` is fitted+replayed *once* (budget `min` = 10/M); the `100/M` and `1000/M` variants derive new `AlertThresholdRule` from frozen validation scores — different alert/budget dirs but identical ranking → not counted as retraining.
* Fingerprint invariant: `parameter_fingerprint` (SHA-256 over `state_dict`) before vs after test replay must match, else `RuntimeError`.

---

## 8. Evaluation

### 8.1 Threshold selection (`src/latmove_tgn/evaluation/thresholds.py`)

Configured budgets `alert_budgets_per_million ∈ {10,100,1000}` (LANL) / `{50000}` (AuthChain). For valid scores of length `n`:

```
target = min(n, n*budget // 1e6)    # if 0 → threshold=1.0 strict (zero alerts)
threshold = descending[target-1]
inclusive = (count(scores ≥ threshold) ≤ target)
semantics = inclusive ? "inclusive" (≥) : "strict" (>)
```

Rarity saturates at `1.0`, so budget selector legitimately produces `strict 1.0 → 0 alerts` at every budget — reported as a baseline property, not a bug (`results/manifest.json:536` rarity rows `0` alerts, `threshold 1.0 strict`).

### 8.2 Event metrics (`src/latmove_tgn/evaluation/event_metrics.py`)

* `precision / recall / F1` at frozen validation threshold
* **Average precision (AP)** — **primary ranking metric** under severe class imbalance
* `false_alerts_per_million` over **label-0 test events** (not "confirmed benign")
* `detection_delay_seconds = min(alerted_malicious_t) - min(malicious_t)` (LANL-relative seconds, not calendar)
* PR arrays `pr_precision/pr_recall/pr_thresholds` via `sklearn.metrics.precision_recall_curve`
* Rarity case: mean F1 `0` at tight budgets is *valid* — small budgets simply miss 700 positives.

### 8.3 Path handling

* Builder `src/latmove_tgn/paths/builder.py:54`: sorted alerts as nodes; beam search depth `1..max_hops-1`; `_can_extend` checks `src==last.dst && ts>last.ts && gap≤1800 && cycle-safe && hops<5`; keeps `beam_width=20` best per depth by `geometric_path_score` (`src/latmove_tgn/paths/scoring.py:16` `exp(mean(log(max(s,1e-12))))`); dedups maximal paths via `_is_contiguous_subpath`.
* LANL: **no ground truth** → `src/latmove_tgn/evaluation/path_metrics.py:27` returns `available:false`, all nullable; `results/tables/path_metrics.csv` and `results/limitations.md` say *exploratory unvalidated alert sequences*.
* AuthChain: `GroundTruthPath` contracts exercised via `ScenarioAdapter` — scenario detection rate, true edge coverage, predicted path precision, exact recovery, first-alert delay, unseen-technique recall (`path_metrics.py:23`).

---

## 9. Reproducibility

### 9.1 Determinism

* Subset selection: `event_id % benign_stride` + `max_*_events` caps (`src/latmove_tgn/data/preprocess.py:65`). No prevalence claims.
* Identity `src/latmove_tgn/data/identity.py:dataset_identity_hash` hashes `source_hashes + Parquet bytes + config + feature_version` → `dataset_hash` `e947b9...` (72 runs, `results/manifest.json:5`).
* One offline clock: all timestamps are LANL-relative seconds, never UTC dates.
* Vocabulary + feature state are strictly past-only; labels never touch benign selection or feature fitting.

### 9.2 Immutable runs

Each `artifacts/runs/<model>-s<seed>-b<budget>-<hash10>/` contains:

```
scores.parquet · alerts.parquet · validation_scores.parquet
paths.json · event_metrics.json · path_metrics.json
timing.json · memory.json · environment.json · config.yaml
manifest.json · validation.json (SHA-256 inventory)
checkpoint/<model>.bin
```

* Run ID = `SHA-256({config dump, dataset_hash, model, seed, budget, git_revision})[:10]` (`src/latmove_tgn/evaluation/evaluator.py:214`).
* Existing valid runs are reused; tampered/incomplete runs raise.

### 9.3 Results package

`src/latmove_tgn/reporting/aggregate.py:749` builds into `results.staging-*` then **atomic `replace(results)`** — no partial publish. Requires uniform config fingerprint + single dataset reconciliation across selected runs. Bootstrap 95% CIs deterministically with `REPORTING_SEED 2026` (`reporting/aggregate.py:97`). Output `results/manifest.json` records generation time, reporting seed, source run IDs, config fingerprint, git revisions, artifact SHA-256 map, and `regeneration.delete_command / rebuild_command`.

```powershell
Remove-Item -LiteralPath ".\results" -Recurse -Force
.\run_project.ps1 -ReuseArtifacts   #  # rebuilds identically from artifacts/runs/
.\.venv\Scripts\python.exe scripts\build_results.py --output results --validate-only
```

---

## 10. API & Dashboard

### 10.1 Read-only research API (`src/latmove_tgn/api/`)

```mermaid
flowchart LR
  RunsDir[(artifacts/runs/)] --> Repo["ArtifactRepository\n+ ScenarioRepository\nvalidate_run / validate_results\nguard on every read"]
  ResDir[(results/)] --> Repo
  Repo --> Router["APIRouter\nroutes.py"]
  Router --> Schemas["schemas.py\nRunInfo / EventRecord /\nPathRecord / RiskTrail"]
  Schemas --> FastAPI["FastAPI + CORS\n/health + /api/v1/*"]
```

Routes:

| Method | Path | Description | Source |
|---|---|---|---|
| `GET` | `/health` | Liveness | `api/app.py` |
| `GET` | `/api/v1/runtime` | CUDA/device probe | `training/device.py` |
| `GET` | `/api/v1/runs` | List locally available runs referenced by the results manifest (`RunInfo`) | `ArtifactRepository.list_runs()` |
| `GET` | `/api/v1/runs/{id}/summary` | Manifest + metrics + timing/memory | `summary()` |
| `GET` | `/api/v1/runs/{id}/events?from_seconds&to_seconds&alerts_only&limit` | Deterministic event window `[from,to)` (default `2000`, max `5000`) | `events()` over `scores.parquet` |
| `GET` | `/api/v1/runs/{id}/stream?alerts_only&limit` | SSE stream (`text/event-stream`) | `run_stream` |
| `GET` | `/api/v1/runs/{id}/paths` | Suspicious paths | `paths()` over `paths.json` |
| `GET` | `/api/v1/results/comparison` | Full comparison CSV as JSON | `comparison()` over `results/tables/comparison.csv` |
| `GET` | `/api/v1/scenario/runs` | AuthChain run list | `ScenarioRepository.list_runs()` |
| `GET` | `/api/v1/scenario/runs/{id}/result` | Per-run scenario result | `result()` |
| `GET` | `/api/v1/scenario/runs/{id}/risk-trail` | Past-only taint trail (`RiskTrail`) | `risk_trail()` over `risk_trail.json` |
| `GET` | `/api/v1/scenario/summary?name=metrics.csv` | Scenario CSV summaries | `summary()` |

All payloads validated by `api/schemas.py` (`scores∈[0,1]`, timestamps `≥0`, half-open `[from,to)` query in `api/routes.py:66`).

### 10.2 Next.js dashboard (`dashboard/`)

```mermaid
flowchart TB
  subgraph Pages["App Router (Next 16)"]
    Home["/ — Demo + live stream"]
    Research["/research — LANL lab (read-only replay)"]
    RunDetail["/runs/[runId] — deep-linkable run"]
    Scenario["/scenario — AuthChain held-out view"]
  end
  subgraph Components["Components"]
    Sel["RunSelector"]
    Cards["MetricCards"]
    Table["ComparisonTable"]
    Charts["ResultCharts (Recharts)"]
    Timeline["EventTimeline"]
    Alerts["AlertTable"]
    Graph["NetworkGraph (Cytoscape)"]
    Replay["ReplayControls (play/pause/speed/filter)"]
    Risk["RiskTrail"]
    ScenView["ScenarioView"]
  end
  subgraph Lib["lib/"]
    ApiClient["api.ts — Zod-validated fetcher"]
    Contracts["contracts.ts — mirrors api/schemas.py"]
    Time["time.ts — LANL-relative seconds helpers"]
    Selection["selection.ts — host/score filters + alert_id selection"]
  end
  Pages --> Components --> Lib --> FastAPI2["FastAPI"]
```

* `dashboard/package.json`: `next 16`, `react 19`, `cytoscape 3.33`, `recharts 3.2`, `@tanstack/react-query 5.90`, `zod 4.1`, `vitest` + `playwright`.
* Selection state: exact `event_id` from time rail + alert table → `EvidencePanel` → highlight exact ordered `SuspiciousPath` edges on `NetworkGraph` (never draws inferred hops).
* Tests: `dashboard/lib/__tests__/` (Vitest) + `dashboard/e2e/replay.spec.ts` (Playwright).

---

## 11. AuthChain benchmark

AuthChain is the **synthetic, fully deterministic** complement to LANL — it fixes two LANL limitations (no path truth, no technique-family separation) so "generalise on unseen attack" can actually be measured.

### 11.1 Generator (`src/latmove_tgn/datasets/authchain.py`)

* `AuthChainSpec`: `seed 2026`, `train_end 115200`, `validation_end 147600`, `end_time 172800`, `scenarios_per_technique 30`, `benign_events 4000`, `benign_chain_fraction 0.25`, `min_hops 2..5`. `v2` keeps attack mass but shifts background `6000 / 0.40` (`docs/manuscript/main.tex:72`).
* 6 known: `RDP/SMB/WinRM/PsExec/ScheduledTask/ServiceInstall`; 4 unseen: `WMI/DCOM/PassTheHash/SSH` — each technique binds a `(auth_type, logon_type)` from `TechniqueSpec`.
* `generate_authchain` is `random.Random(seed)`-deterministic; events sorted `(timestamp, event_id)`; `write_authchain_bundle` emits `authchain.csv + authchain_manifest.json` with SHA-256.

### 11.2 Held-out protocol (`src/latmove_tgn/datasets/scenario_adapter.py` + `src/latmove_tgn/evaluation/scenario_benchmark.py`)

```mermaid
flowchart TB
  Gen["AuthChain generator\nknown 6 techniques\n+ benign traffic"] --> Split{"temporal_leave_one_technique_out\n(held-out, e.g. WMI)"}
  Split -->|remove held-out + all unseen\nfrom train & validation| TrainValid["train / validation\n(only known techniques)"]
  Split -->|held-out strictly after validation_end| Test["test\n(future, held-out technique)"]
  TrainValid --> Std["Standardize neural features\n(train stats only)"]
  Std --> FitBench["Fit model on train\nTGN / STAR-TGN / ablations\nGRU / GraphSAGE / Isolation Forest / Rarity"]
  FitBench --> ValThresh["Validation-only threshold\nbudget 50000/M"]
  ValThresh --> ScoreTest["Score test chronologically\n(score_before_observe)"]
  ScoreTest --> Metrics["Event + path metrics\nunseen_technique_recall\nscenario_detection_rate\ntrue_edge_coverage"]
```

* Documented collapse without standardisation (`docs/experiment-protocol.md:144`): raw counts >100 deaden ReLU edge encoders → constant score → chance rank. Fixed by training-only standardisation for the scenario protocol.
* Pre-registered gates `G1..G4` (`docs/experiment-protocol.md:151`, `results/scenario/gate_verdict.json`): `G1 star_tgn unseen recall > tgn with non-overlapping bootstrap CIs`, `G3 star_tgn > star_tgn_no_rps`. Verdict `G1 fail / G2 fail / G3 pass / G4 fail` → paper is **benchmark + negative result**, reported without spin (`docs/manuscript/main.tex`).

---

## 12. Deployment & operations

```mermaid
flowchart LR
  subgraph DevHost["Developer / Reviewer host"]
    venv[[.venv\nuv sync --extra dev\ntorch CPU/GPU wheel]]
    node[[dashboard/node_modules\nnpm ci]]
    verify[[verify_project.ps1\n8 gates]]
    run[[run_project.ps1]]
    start[[start_app.ps1\n--ApiPort 8000\n--DashboardPort 3000\n--OpenBrowser]]
    stop[[stop_app.ps1\nverified shutdown]]
    logs[[artifacts/app-logs/\n+ app-processes.json]]
  end
  Git[(Git)]
  run --> verify
  start --> logs
  stop -.-> logs
  DevHost --- Git
```

* `run_project.ps1` gates: `uv`, `node`, `npm`, free disk `≥5 GB`, dataset acquisition (mirror default `https://lanl.ma.ic.ac.uk/data/cyber1/` vs `official-token` with process-only `LANL_DOWNLOAD_EMAIL`), deterministic preprocess, immutable runs, atomic `results/`, hash validation.
* `start_app.ps1` refuses occupied ports and validates the complete `results/` package before serving.
* Verification `verify_project.ps1` runs 8 gates: `pytest`, `ruff`, `mypy --strict`, `results --validate-only`, TS `typecheck` + `vitest`, Next production `build`, `npm audit` high-severity gate, Playwright Chrome E2E.
* Raw/compressed data + `artifacts/runs/` + `data/processed/` are `.gitignore`-excluded; `results/` is deletable/regenerable; `data/fixtures/` + `data/scenarios/controlled_auth.csv` are tracked tiny fixtures.

---

## 13. Deferred scope & roadmap

Explicitly deferred since `docs/source/2026-08-11-tgnn-lateral-movement.md:1279`:

> `TGAT comparison · flow/DNS/process fusion · heterogeneous user-host-process graph · learned path-level neural head · Kafka/streaming · Neo4j/PostgreSQL · live packet capture · automated attack execution · enterprise deployment`

All deferred features require the core matrix + dashboard to be complete first (Gates A–D of the plan). The "mixture for SOTA" roadmap from the earlier review slots against this deferred list:

| Want | Which deferred item it maps to | Where to implement |
|---|---|---|
| TGAT attention over neighbours | TGAT comparison | `src/latmove_tgn/models/tgn.py:_neighbour_matrix` |
| Technique-invariant generalisation | — (STAR-TGN TIM + future domain-adversarial) | `src/latmove_tgn/models/star_tgn.py:_edge_matrix` / `_should_mask` |
| Learned path ranking | learned path-level neural head | new `src/latmove_tgn/paths/ranker.py` + `paths/builder.py` as candidate generator |
| Multi-source fusion | flow/DNS/process fusion + heterogeneous graph | new `src/latmove_tgn/data/*_parser.py` + heterogeneous TGN |

See §5 for how STAR-TGN already covers a TGAT/TGNN hybrid via TPA and why its current tradeoff (G3 pass, G1 fail) motivates the roadmap.

### Locked execution plan (Option B, conference target)

The roadmap above is directional. The executed plan is locked to **Option B —
SOTA push (Phases 0/1/2 plus conference-grade evaluation)**; the learned path
ranker stays deferred, so LANL path reconstruction remains explicitly
heuristic (`results/limitations.md`).

| Phase | Scope | Gate before the next phase |
|---|---|---|
| 0 — Repair | Train-only feature standardisation for the LANL matrix (`features/scaling.py`, `feature_version` `causal-case-control-v3`) + per-model hyper-parameter files (`models/hyperparams.py`, `configs/models/*.yaml`) | Collapse gone and base `tgn` recovers to the GRU ballpark on `results/tables/comparison.csv` |
| 1 — TGAT | New registry name `tgn_attn` (base `tgn` stays frozen) with temporal attention over recent neighbours + `tgn_attn_no_attn` ablation | `tgn_attn` AP > `tgn` with non-overlapping bootstrap CIs and the ablation ≈ `tgn` |
| 2 — Generalize | New registry name `star_tgn_v2`: hard negatives, gradient-reversal TIM, gated risk mixture + ablations; pre-registered gates G1′/G3′/G5′ recorded **before** running | G1′ and G3′ pass on the AuthChain held-out-technique matrix |
| 4c — Evaluation | Seeds 42–46, bootstrap 2000, XGBoost baseline, calibration curves, isotonic late fusion | Manuscript claims updated only from regenerated artifacts |

Honesty rules that override convenience: frozen model names never change
behaviour; results/artifacts are never overwritten (new work ships under new
run identities); new gates are dated and recorded before the runs that test
them; one mechanism per gate.

---

## 14. Design decisions

| # | Decision | Consequence |
|---|---|---|
| ADR-01 | **Half-open chronological splits + atomic same-timestamp batches** | Boundary never cuts a second; integration tests assert non-overlap, sorted time, stable event hashes |
| ADR-02 | **Past-only causal features (`transform` before `observe`)** | Leakage audit is mechanical; `tests/unit/features/test_causal_features.py` asserts future ≠ past impact |
| ADR-03 | **One `EventScorer` contract for every model** | Fair comparison — difference is representation, not eval order; enforced by `replay_batches` |
| ADR-04 | **Exact 4-field red-team join with reconciliation accounting** | No invented positives; 14 unmatched + 1 ambiguous excluded and archived; prevents silent label inflation |
| ADR-05 | **Enriched case-control subset (stride + caps) over full replay** | Laptop-reproducible benchmark; must be disclosed as subset, not "all 58 days" |
| ADR-06 | **Validation-only threshold per operational budget (per-million)** | Realistic SOC operating points; explains low F1 at tight budgets without implying broken detector |
| ADR-07 | **Bootstrap CIs + reporting seed `2026` across 3 seeds** | Prevents HARKing via seed-picking; `results/tables/comparison.csv` carries `mean±SD±CI` |
| ADR-08 | **Immutable runs + atomic `staging→replace` + SHA-256 manifests** | Any tampered or partial build fails closed; dashboards/APIs refuse invalid artifacts |
| ADR-09 | **Read-only API + reproducible results package** | Dashboard is audit tool, not detector; no training or live sniffing in production path |
| ADR-10 | **AuthChain + pre-registered gates as the "unseen-attack" claim vehicle** | LANL path/metric claims explicitly labelled unavailable; scenario truth is measured separately |

---

## 15. References

* A. D. Kent, *Comprehensive, Multi-Source Cyber-Security Events*, LANL, 2015. DOI archived in `download_receipt.json`; official page <https://csr.lanl.gov/data/cyber1/> — `docs/references.bib`.
* E. Rossi et al., *Temporal Graph Networks for Deep Learning on Dynamic Graphs*, ICML Workshop / arXiv:2006.10637, 2020.
* D. Xu et al., *Inductive Representation Learning on Temporal Graphs*, ICLR 2020 (TGAT).
* W. L. Hamilton et al., *Inductive Representation Learning on Large Graphs*, NeurIPS 2017 (GraphSAGE).
* F. T. Liu et al., *Isolation Forest*, ICDM 2008.
* K. Cho et al., *Learning Phrase Representations using RNN Encoder-Decoder*, EMNLP 2014 (GRU).
* R. Sommer & V. Paxson, *Outside the Closed World: On Using Machine Learning for Network Intrusion Detection*, IEEE S&P 2010 — motivates separate synthetic vs LANL claims.

---

## 16. Appendix

### 16.1 Diagram sources & rendering

All diagrams are **Mermaid** (GitHub/Markdown-native). Files plus live-renderable code blocks:

* This document: `docs/architecture.md` — single source of truth for review.
* Concepts: `docs/design/dashboard-desktop-concept.png`, `dashboard-mobile-concept.png`.
* Code truth: `src/latmove_tgn/contracts.py`, `config.py`, `models/tgn.py`, `star_tgn.py`, `features/causal_features.py`, `evaluation/evaluator.py`, `reporting/aggregate.py`, `api/routes.py`, `api/repository.py`.

If Mermaid does not render in your viewer, paste any ` ```mermaid ` block into <https://mermaid.live> — or use `docs/architecture.mmd` stubs generated from this document (none are required at build time).

### 16.2 Artifact map for reviewers

| Artifact | Location | How to verify |
|---|---|---|
| LANL receipt | `data/raw/lanl/download_receipt.json` | DOI, byte counts, SHA-256 |
| Subset manifest | `data/processed/lanl/subset_manifest.json` | `dataset_hash`, per-split hashes, red-team counts |
| Run (one of 72) | `artifacts/runs/<run_id>/manifest.json + validation.json` | `validate_run` |
| Run set | `artifacts/runs/paper-active-run-set.json` | `validate_active_run_set_records` |
| Results package | `results/manifest.json + tables/*.csv + figures/*.pdf` | `scripts/build_results.py --validate-only` |
| Manuscript | `docs/manuscript/main.pdf` | figures via `scripts/make_manuscript_figures.py` |

### 16.3 Repro commands (from repo root, PowerShell)

```powershell
# Full paper pipeline (downloads if absent; overnight)
.\run_project.ps1 -Config configs\paper.yaml

# Fast verification from existing artifacts
.\run_project.ps1 -ReuseArtifacts
.\.venv\Scripts\python.exe scripts\build_results.py --output results --validate-only

# Tiny dev smoke
.\run_project.ps1 -Config configs\dev.yaml -SkipDownload

# Serve for review
.\start_app.ps1 -OpenBrowser    # http://127.0.0.1:3000  +  http://127.0.0.1:8000/docs
.\stop_app.ps1

# Full gate
.\verify_project.ps1   # pytest + ruff + mypy + TS + Vitest + Next build + npm audit + Playwright
```

