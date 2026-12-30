# TGNN Lateral-Movement Research Prototype Implementation Plan

> **Historical plan notice (2026-08-12):** This file records the original implementation intent, not the delivered experimental scope. The production matrix does **not** implement or execute the proposed controlled-scenario adapter, path-ground-truth evaluation, or unseen-technique evaluation. Current LANL path sequences are exploratory and unvalidated. Only generated artifacts and the root README describe claimable results.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox ([ ]) syntax for tracking.

**Goal:** Build a local, reproducible LANL authentication-event research prototype that compares TGN with traditional, sequence, and static-graph baselines, reconstructs suspicious paths, serves saved runs, and completely regenerates a deleted results directory.

**Architecture:** A Python package streams the official LANL gzip archive into audited chronological Parquet partitions, applies one score-before-observe contract to all models, and saves immutable run artifacts. A results builder validates and aggregates those artifacts into paper tables and figures; a read-only FastAPI service and Next.js dashboard replay them without importing training code.

**Tech Stack:** Python 3.11 via uv, Polars, PyArrow, DuckDB, NumPy, scikit-learn, PyTorch, PyTorch Geometric, FastAPI, Pydantic, PyYAML, Typer, pytest, Ruff, mypy, Next.js, TypeScript, Cytoscape.js, Recharts, TanStack Query, Zod, Vitest, Playwright, and Windows PowerShell 5.1 or newer.

## Global Constraints

- Work only in C:\Users\nitro\OneDrive\Desktop\MajorProject.
- Version one uses LANL authentication events and red-team labels; flow, DNS, process, and live packet capture are excluded.
- Keep the complete auth.txt.gz and redteam.txt.gz archives locally but run laptop-sized experiments on a deterministic documented chronological subset.
- Never randomly split or shuffle temporal events.
- Use half-open [start, end) windows and keep equal timestamps in one atomic batch.
- Calculate features and scores before updating causal feature state or model memory.
- Fit vocabularies, scalers, models, hyperparameters, and thresholds from training/validation data only.
- Pass test labels only to metric functions after chronological inference has completed.
- Run stochastic comparisons with seeds 42, 43, and 44.
- Keep LANL event-level results separate from controlled-scenario path and unseen-technique results.
- Do not fabricate, hide, or tune against an unfavourable model comparison.
- Raw data, processed data, checkpoints, and large run artifacts stay out of Git.
- Deleting results and running .\run_project.ps1 must regenerate a complete validated results package.
- The dashboard reads saved artifacts; it does not train models or inspect live traffic.

## Planned File Map

- pyproject.toml: package metadata, Python dependencies, pytest, Ruff, and mypy settings.
- uv.lock and .python-version: reproducible Python 3.11 environment.
- run_project.ps1: one-command data, experiment, and result regeneration.
- start_app.ps1: local API and dashboard launcher.
- verify_project.ps1: complete backend, frontend, and regeneration verification.
- configs/: development, paper, model, ablation, and scenario configurations.
- src/latmove_tgn/: focused Python modules for contracts, data, features, models, paths, evaluation, reporting, API, and orchestration.
- scripts/: thin command-line entry points that call package modules.
- tests/: unit, integration, data-quality, and fixture tests.
- dashboard/: Next.js replay and comparison application.
- data/: ignored raw and processed files plus tracked tiny fixtures and controlled scenario definitions.
- artifacts/runs/: ignored immutable per-run model artifacts.
- results/: regenerable research tables, figures, summaries, and provenance.
- docs/: dataset, experiment, result, troubleshooting, and approved planning documents.

---

### Task 1: Bootstrap a Reproducible Project and CLI

**Files:**
- Create: .python-version
- Create: pyproject.toml
- Create: .gitignore
- Create: src/latmove_tgn/__init__.py
- Create: src/latmove_tgn/cli.py
- Create: tests/unit/test_smoke.py

**Interfaces:**
- Produces: importable latmove_tgn package with __version__ = "0.1.0".
- Produces: python -m latmove_tgn.cli version.
- Produces: uv-managed Python 3.11 environment.

- [ ] **Step 1: Write the failing package and CLI test**

    from typer.testing import CliRunner
    from latmove_tgn import __version__
    from latmove_tgn.cli import app

    def test_package_and_cli_report_version() -> None:
        assert __version__ == "0.1.0"
        result = CliRunner().invoke(app, ["version"])
        assert result.exit_code == 0
        assert result.stdout.strip() == "0.1.0"

- [ ] **Step 2: Verify the test fails for the missing package**

Run:

    uv run --python 3.11 pytest tests/unit/test_smoke.py -q

Expected: collection fails because latmove_tgn is not importable.

- [ ] **Step 3: Create project configuration and minimal package**

Use src layout and declare Python >=3.11,<3.13. Runtime dependencies are duckdb, fastapi, httpx, numpy, polars, pyarrow, pydantic, pyyaml, scikit-learn, scipy, torch, torch-geometric, typer, uvicorn, xgboost, matplotlib, seaborn, psutil, and platformdirs. Development dependencies are mypy, pandas-stubs, pytest, pytest-cov, pytest-timeout, respx, and ruff.

    # src/latmove_tgn/__init__.py
    __version__ = "0.1.0"

    # src/latmove_tgn/cli.py
    import typer
    from latmove_tgn import __version__

    app = typer.Typer(no_args_is_help=True)

    @app.command()
    def version() -> None:
        typer.echo(__version__)

    if __name__ == "__main__":
        app()

- [ ] **Step 4: Add ignore rules**

Ignore .venv, __pycache__, .pytest_cache, .ruff_cache, .mypy_cache, data/raw, data/processed, artifacts/runs, dashboard/node_modules, dashboard/.next, download partial files, and temporary results staging directories. Do not ignore data/fixtures, data/scenarios, results, or docs.

- [ ] **Step 5: Lock and verify the environment**

Run:

    uv python install 3.11
    uv sync --all-extras
    uv run pytest tests/unit/test_smoke.py -q
    uv run ruff check src tests

Expected: one passing test and zero lint errors.

- [ ] **Step 6: Commit**

    git add .python-version pyproject.toml uv.lock .gitignore src tests
    git commit -m "chore: bootstrap reproducible TGNN project"

---

### Task 2: Define Typed Configuration and Shared Contracts

**Files:**
- Create: src/latmove_tgn/config.py
- Create: src/latmove_tgn/contracts.py
- Create: configs/dev.yaml
- Create: configs/paper.yaml
- Create: tests/unit/test_config.py
- Create: tests/unit/test_contracts.py

**Interfaces:**
- Produces: load_config(path: Path) -> AppConfig.
- Produces: SplitConfig, SubsetConfig, PathConfig, ExperimentConfig, AppConfig.
- Produces: AuthEvent, EventBatch, AlertEdge, SuspiciousPath, RunManifest, AuditReport.

- [ ] **Step 1: Write failing configuration tests**

    from pathlib import Path
    import pytest
    from latmove_tgn.config import AppConfig, load_config

    def test_split_boundaries_are_ordered() -> None:
        with pytest.raises(ValueError, match="train_end"):
            AppConfig.model_validate({
                "split": {"train_end": 20, "validation_end": 20}
            })

    def test_dev_config_uses_three_research_seeds() -> None:
        config = load_config(Path("configs/dev.yaml"))
        assert config.experiment.seeds == (42, 43, 44)
        assert config.path.min_hops == 2
        assert config.path.max_hops == 5

- [ ] **Step 2: Verify configuration tests fail**

    uv run pytest tests/unit/test_config.py -q

Expected: import failure for latmove_tgn.config.

- [ ] **Step 3: Implement validated configuration**

Use immutable Pydantic models. SplitConfig validates train_end < validation_end. PathConfig validates score thresholds in [0,1], min_hops >= 2, max_hops >= min_hops, positive beam width, and positive gap. ExperimentConfig requires exactly unique integer seeds and non-empty models.

The development config uses the tracked fixture, tiny training limits, CPU, and models rarity plus tgn. The paper config uses the LANL subset, device auto, seeds 42/43/44, models rarity, isolation_forest, gru, graphsage, and tgn, and alert budgets 10/100/1000 per million.

- [ ] **Step 4: Write and implement immutable contract tests**

    import pytest
    from latmove_tgn.contracts import AuthEvent, EventBatch

    def test_event_batch_rejects_mixed_out_of_order_timestamps() -> None:
        events = (
            AuthEvent(1, 20, "U1", "C1", "C2", "NTLM", "Network", True, 0),
            AuthEvent(2, 19, "U1", "C2", "C3", "NTLM", "Network", True, 0),
        )
        with pytest.raises(ValueError, match="non-decreasing"):
            EventBatch(events=events)

AuthEvent carries event_id, timestamp, source_user, source_host, destination_host, authentication_type, logon_type, success, and label. EventBatch exposes one timestamp batch and rejects unequal timestamps because inference calls are atomic by timestamp.

- [ ] **Step 5: Run focused verification**

    uv run pytest tests/unit/test_config.py tests/unit/test_contracts.py -q
    uv run mypy src/latmove_tgn/config.py src/latmove_tgn/contracts.py

- [ ] **Step 6: Commit**

    git add configs src/latmove_tgn/config.py src/latmove_tgn/contracts.py tests/unit
    git commit -m "feat: define configuration and temporal contracts"

---

### Task 3: Acquire, Parse, and Label Official LANL Data

**Files:**
- Create: src/latmove_tgn/data/download.py
- Create: src/latmove_tgn/data/lanl_parser.py
- Create: src/latmove_tgn/data/labels.py
- Create: scripts/download_lanl.py
- Create: data/fixtures/auth_small.txt
- Create: data/fixtures/redteam_small.txt
- Create: tests/unit/data/test_download.py
- Create: tests/unit/data/test_lanl_parser.py
- Create: tests/unit/data/test_labels.py

**Interfaces:**
- Produces: request_download_urls(email: str, usage: str) -> dict[str, str].
- Produces: download_resumable(url: str, destination: Path, minimum_free_bytes: int) -> DownloadReceipt.
- Produces: iter_auth_events(path: Path) -> Iterator[AuthEvent].
- Produces: read_redteam_keys(path: Path) -> set[RedTeamKey].
- Produces: label_event(event: AuthEvent, keys: set[RedTeamKey]) -> AuthEvent.

- [ ] **Step 1: Add hand-checkable fixture data**

auth_small.txt:

    10,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success
    17,U8@DOM1,U8@DOM1,C8,C7,Kerberos,Network,LogOn,Success
    20,U2@DOM1,U2@DOM1,C2,C3,NTLM,Network,LogOn,Success
    20,U9@DOM1,U9@DOM1,C8,C6,Kerberos,Network,LogOn,Success
    30,U3@DOM1,U3@DOM1,C3,C4,NTLM,Network,LogOn,Success
    40,U4@DOM1,U4@DOM1,C9,C9,Negotiate,Service,LogOn,Success

redteam_small.txt:

    20,U2@DOM1,C2,C3
    30,U3@DOM1,C3,C4

- [ ] **Step 2: Write failing parser and exact-label tests**

    from pathlib import Path
    from latmove_tgn.data.labels import attach_labels
    from latmove_tgn.data.lanl_parser import iter_auth_events, read_redteam_keys

    FIXTURES = Path("data/fixtures")

    def test_auth_parser_uses_all_documented_fields() -> None:
        row = next(iter_auth_events(FIXTURES / "auth_small.txt"))
        assert row.timestamp == 10
        assert row.source_user == "U1@DOM1"
        assert row.source_host == "C1"
        assert row.destination_host == "C2"
        assert row.success is True

    def test_label_join_is_exact_and_does_not_duplicate() -> None:
        events = list(iter_auth_events(FIXTURES / "auth_small.txt"))
        keys = read_redteam_keys(FIXTURES / "redteam_small.txt")
        labelled, report = attach_labels(events, keys)
        assert len(labelled) == len(events)
        assert sum(event.label for event in labelled) == 2
        assert report.unmatched_keys == ()
        assert report.duplicate_matches == ()

- [ ] **Step 3: Verify parser tests fail**

    uv run pytest tests/unit/data/test_lanl_parser.py tests/unit/data/test_labels.py -q

- [ ] **Step 4: Implement streaming parsing and exact labelling**

Use csv.reader. Open .gz paths with gzip.open(path, "rt", newline="") and plain fixtures with path.open(newline=""). Reject rows with field counts other than nine or invalid integer timestamps. Accept only LogOn orientation rows, map Success to True and Failure to False, and preserve question-mark categories as explicit unknown values. Match labels on timestamp, source user, source host, and destination host. Report any key matching zero or more than one event.

- [ ] **Step 5: Write failing resumable-download tests**

Use respx to return a 206 response after a Range request. Assert that a .part file resumes, Content-Range is respected, the final rename occurs only at the expected byte count, insufficient disk raises before HTTP access, and the LANL token request does not persist the supplied email in logs or manifests.

    def test_resume_uses_existing_partial_length(tmp_path, respx_mock) -> None:
        part = tmp_path / "auth.txt.gz.part"
        part.write_bytes(b"abc")
        route = respx_mock.get("https://example.test/auth").mock(
            return_value=httpx.Response(
                206,
                headers={"Content-Range": "bytes 3-5/6"},
                content=b"def",
            )
        )
        receipt = download_resumable(
            "https://example.test/auth",
            tmp_path / "auth.txt.gz",
            minimum_free_bytes=1,
        )
        assert route.calls[0].request.headers["Range"] == "bytes=3-"
        assert receipt.bytes_written == 6
        assert (tmp_path / "auth.txt.gz").read_bytes() == b"abcdef"

- [ ] **Step 6: Implement official token and resumable download**

Request /data-fence/token with email and usage query parameters. Build URLs from the returned path token and the official /data-fence/{token}/cyber1/auth.txt.gz and redteam.txt.gz paths. Stream chunks to .part files, fsync, validate advertised Content-Length or Content-Range, calculate SHA-256, and atomically rename. The script defaults the usage statement to "Academic research prototype for temporal graph neural network lateral-movement detection" and requires email through --email or LANL_DOWNLOAD_EMAIL without saving it.

- [ ] **Step 7: Run tests and fixture download help**

    uv run pytest tests/unit/data/test_download.py tests/unit/data/test_lanl_parser.py tests/unit/data/test_labels.py -q
    uv run python scripts/download_lanl.py --help

- [ ] **Step 8: Commit**

    git add src/latmove_tgn/data scripts/download_lanl.py data/fixtures tests/unit/data
    git commit -m "feat: acquire and parse official LANL data"

---

### Task 4: Build Leakage-Safe Splits, Causal Features, and Audited Parquet

**Files:**
- Create: src/latmove_tgn/data/splits.py
- Create: src/latmove_tgn/features/causal_features.py
- Create: src/latmove_tgn/data/preprocess.py
- Create: src/latmove_tgn/data/subset.py
- Create: src/latmove_tgn/data/audit.py
- Create: scripts/preprocess_lanl.py
- Create: scripts/audit_dataset.py
- Create: tests/unit/data/test_splits.py
- Create: tests/unit/features/test_causal_features.py
- Create: tests/integration/test_preprocess_fixture.py
- Create: tests/data_quality/test_dataset_audit.py

**Interfaces:**
- Produces: assign_split(timestamp: int, config: SplitConfig) -> Literal["train", "validation", "test"].
- Produces: group_atomic_batches(events: Iterable[AuthEvent]) -> Iterator[EventBatch].
- Produces: CausalFeatureState.transform(batch: EventBatch) -> np.ndarray.
- Produces: CausalFeatureState.observe(batch: EventBatch) -> None.
- Produces: preprocess_lanl(config: AppConfig) -> DatasetManifest.
- Produces: audit_dataset(path: Path, manifest: DatasetManifest) -> AuditReport.

- [ ] **Step 1: Write failing half-open split and timestamp-atomicity tests**

    def test_split_boundaries_are_half_open() -> None:
        config = SplitConfig(train_end=20, validation_end=30)
        assert assign_split(19, config) == "train"
        assert assign_split(20, config) == "validation"
        assert assign_split(29, config) == "validation"
        assert assign_split(30, config) == "test"

    def test_equal_timestamps_stay_in_one_batch() -> None:
        batches = list(group_atomic_batches(fixture_events))
        batch_at_20 = next(batch for batch in batches if batch.timestamp == 20)
        assert tuple(event.event_id for event in batch_at_20.events) == (2, 3)

- [ ] **Step 2: Verify split tests fail, then implement**

    uv run pytest tests/unit/data/test_splits.py -q

assign_split compares timestamps only. group_atomic_batches rejects a decreasing input timestamp and yields all events at one timestamp together. Split validation rejects overlapping event IDs, timestamps shared by splits, and published red-team labels in the configured benign training/validation windows.

- [ ] **Step 3: Write failing causal-feature tests**

    def test_future_events_cannot_change_past_features() -> None:
        prefix = calculate_features(fixture_events[:3])
        full = calculate_features(fixture_events)
        np.testing.assert_allclose(prefix, full[:3])

    def test_equal_timestamp_events_do_not_observe_each_other() -> None:
        state = CausalFeatureState()
        batch = EventBatch(events=two_events_at_time_20)
        before = state.snapshot()
        features = state.transform(batch)
        assert state.snapshot() == before
        np.testing.assert_allclose(features[0, PAIR_COUNT], 0.0)
        np.testing.assert_allclose(features[1, PAIR_COUNT], 0.0)
        state.observe(batch)
        assert state.total_events == 2

- [ ] **Step 4: Implement nine causal feature groups**

Track prior pair count, source recency, destination recency, source recent fan-out, destination recent fan-in, source success/failure rate, authentication/logon categorical IDs fitted on training, self-loop, and time gaps. transform is pure with respect to state. observe applies an entire equal-timestamp batch only after transform.

- [ ] **Step 5: Write failing fixture preprocessing and audit tests**

Assert deterministic event IDs, exact row count, exact label count, Parquet schema, split partitions, non-null required fields, finite features, archive/fixture SHA-256 in the manifest, and identical output fingerprints across two runs. The audit must fail after deliberately duplicating an event or assigning one timestamp to two splits.

- [ ] **Step 6: Implement streaming subset selection and Parquet writing**

Read chronological rows, attach exact labels, and apply the configured subset policy. The paper policy preserves all labelled test events and selects deterministic benign context windows around their time ranges plus earlier benign train/validation windows. Selection rules are configuration, not learned from model scores. Write temporary Parquet partitions by split/day bucket, validate, then atomically replace data/processed/lanl. Record source hashes, time ranges, counts, class counts, row exclusions, rules, and feature version in subset_manifest.json.

- [ ] **Step 7: Run data gates**

    uv run pytest tests/unit/data/test_splits.py tests/unit/features/test_causal_features.py -q
    uv run pytest tests/integration/test_preprocess_fixture.py -q
    uv run pytest tests/data_quality/test_dataset_audit.py -q

- [ ] **Step 8: Commit**

    git add src/latmove_tgn/data src/latmove_tgn/features scripts configs tests
    git commit -m "feat: preprocess leakage-safe temporal datasets"

---

### Task 5: Standardize Model Replay and Add Traditional Baselines

**Files:**
- Create: src/latmove_tgn/models/base.py
- Create: src/latmove_tgn/models/rarity.py
- Create: src/latmove_tgn/models/feature_models.py
- Create: src/latmove_tgn/models/registry.py
- Create: src/latmove_tgn/evaluation/thresholds.py
- Create: src/latmove_tgn/evaluation/event_metrics.py
- Create: tests/unit/models/test_model_contract.py
- Create: tests/unit/models/test_rarity.py
- Create: tests/unit/models/test_isolation_forest.py
- Create: tests/unit/evaluation/test_thresholds.py
- Create: tests/unit/evaluation/test_event_metrics.py

**Interfaces:**
- Produces: EventScorer protocol with fit, score_before_observe, observe, reset_state, save, and load.
- Produces: PairRarityScorer and IsolationForestScorer.
- Produces: select_threshold_for_alert_budget(validation_scores, budget).
- Produces: compute_event_metrics(labels, scores, threshold) -> EventMetrics.

- [ ] **Step 1: Write a failing call-order contract test**

    def test_replay_scores_before_observing_each_batch() -> None:
        scorer = SpyScorer()
        replay(scorer, batches)
        assert scorer.calls == [
            ("score", 10), ("observe", 10),
            ("score", 17), ("observe", 17),
            ("score", 20), ("observe", 20),
            ("score", 30), ("observe", 30),
            ("score", 40), ("observe", 40),
        ]

- [ ] **Step 2: Verify failure and implement the protocol/replay loop**

    uv run pytest tests/unit/models/test_model_contract.py -q

The replay function passes no labels to scorer methods and freezes model parameters before test replay. It rejects missing scores, non-finite scores, wrong batch lengths, and parameter changes.

- [ ] **Step 3: Write failing hand-calculated metric tests**

    def test_event_metrics_match_hand_calculation() -> None:
        metrics = compute_event_metrics(
            labels=np.array([1, 0, 1, 0]),
            scores=np.array([0.9, 0.8, 0.2, 0.1]),
            threshold=0.5,
        )
        assert (metrics.tp, metrics.fp, metrics.fn, metrics.tn) == (1, 1, 1, 1)
        assert metrics.precision == pytest.approx(0.5)
        assert metrics.recall == pytest.approx(0.5)
        assert metrics.f1 == pytest.approx(0.5)
        assert metrics.average_precision == pytest.approx(5 / 6)
        assert metrics.false_alerts_per_million == pytest.approx(500_000)

The denominator for false alerts per million is benign test events, so one false alert among two benign events equals 500,000.

- [ ] **Step 4: Implement thresholds and metrics**

Select thresholds from validation scores only by descending score rank at 10, 100, or 1000 alerts per million validation events. Report confusion counts, precision, recall, F1, average precision, PR curve coordinates, false alerts per million benign events, and detection delay when labels include timestamps. Return null rather than zero for unavailable path metrics.

- [ ] **Step 5: Write and implement baseline tests**

Pair rarity returns 1 / (1 + previous pair count), then observe increments counts. Isolation Forest fits training feature vectors only and exposes a monotonic [0,1] anomaly rank calibration fitted on validation predictions without test labels. Tests prove appending future events cannot change prefix scores, changing labels cannot change scores, reset_state works, and checkpoint reload reproduces scores.

- [ ] **Step 6: Run focused checks**

    uv run pytest tests/unit/models/test_model_contract.py tests/unit/models/test_rarity.py tests/unit/models/test_isolation_forest.py tests/unit/evaluation -q
    uv run ruff check src/latmove_tgn/models src/latmove_tgn/evaluation tests/unit

- [ ] **Step 7: Commit**

    git add src/latmove_tgn/models src/latmove_tgn/evaluation tests/unit
    git commit -m "feat: add replay contract and anomaly baselines"

---

### Task 6: Add Reproducible Negative Sampling, GRU, and GraphSAGE

**Files:**
- Create: src/latmove_tgn/training/negative_sampling.py
- Create: src/latmove_tgn/training/checkpoint.py
- Create: src/latmove_tgn/models/gru.py
- Create: src/latmove_tgn/models/graphsage.py
- Create: configs/models/gru.yaml
- Create: configs/models/graphsage.yaml
- Create: tests/unit/training/test_negative_sampling.py
- Create: tests/unit/models/test_gru.py
- Create: tests/unit/models/test_graphsage.py
- Create: tests/integration/test_neural_checkpoint_replay.py

**Interfaces:**
- Produces: TemporalNegativeSampler.sample(source, true_destination, count, generator) -> Tensor.
- Produces: GRULinkScorer implementing EventScorer.
- Produces: GraphSAGELinkScorer implementing EventScorer.
- Produces: save_checkpoint(path, model, optimizer, metadata) and load_checkpoint(path).

- [ ] **Step 1: Write failing temporal negative-sampling tests**

    def test_sampler_uses_only_nodes_seen_before_current_batch() -> None:
        sampler = TemporalNegativeSampler(seed=42, exclude_self_loops=True)
        sampler.observe_nodes(("C1", "C2"))
        negatives = sampler.sample("C1", "C2", count=16)
        assert set(negatives) <= {"C1", "C2"}
        assert "C2" not in negatives
        assert "C1" not in negatives
        assert "C_future" not in negatives

Also assert fixed seeds reproduce sequences and current-batch nodes become eligible only after observe.

- [ ] **Step 2: Verify failure and implement the sampler**

    uv run pytest tests/unit/training/test_negative_sampling.py -q

Use torch.Generator with recorded seed. If fewer eligible nodes exist than requested, sample with replacement. Raise a descriptive error when no eligible destination exists.

- [ ] **Step 3: Write failing GRU and GraphSAGE shape/overfit tests**

Each model must produce one finite score per event, ignore labels, lower fixture training loss over 50 steps, freeze weights during replay, reset state between seeds, and reload a checkpoint that reproduces the next score.

- [ ] **Step 4: Implement GRU temporal baseline**

Encode event categories/features, maintain a hidden state per source, and predict real destination embeddings against temporal negatives. The public anomaly score is one minus sigmoid(real-link logit). Equal-timestamp events use the same pre-batch hidden state and update only in observe.

- [ ] **Step 5: Implement static GraphSAGE baseline**

Build the graph from training edges only. Train two GraphSAGE layers and a dot-product/MLP link decoder using observed edges and sampled non-edges. Validation/test scoring may use learned node embeddings plus unknown-node embeddings but must not add temporal order or TGN memory. Online observe is a no-op during evaluation so the graph stays static.

- [ ] **Step 6: Implement safe checkpoints**

Save model state, optimizer state, vocabulary, scaler, model config, feature version, seed, visible-node mapping, and dependency metadata. Load with weights_only-safe semantics where supported and validate model/config compatibility.

- [ ] **Step 7: Run neural baseline checks**

    uv run pytest tests/unit/training/test_negative_sampling.py tests/unit/models/test_gru.py tests/unit/models/test_graphsage.py -q
    uv run pytest tests/integration/test_neural_checkpoint_replay.py -q

- [ ] **Step 8: Commit**

    git add src/latmove_tgn/training src/latmove_tgn/models configs/models tests
    git commit -m "feat: add GRU and GraphSAGE baselines"

---

### Task 7: Implement a Causal Temporal Graph Network and Ablations

**Files:**
- Create: src/latmove_tgn/features/message_encoder.py
- Create: src/latmove_tgn/models/tgn.py
- Create: src/latmove_tgn/training/trainer.py
- Create: configs/models/tgn.yaml
- Create: configs/ablations/tgn_no_time.yaml
- Create: configs/ablations/tgn_no_memory.yaml
- Create: configs/ablations/tgn_no_edge_features.yaml
- Create: tests/unit/models/test_tgn_memory.py
- Create: tests/unit/models/test_tgn_ablations.py
- Create: tests/integration/test_tgn_checkpoint_replay.py

**Interfaces:**
- Produces: MessageEncoder.
- Produces: TGNScorer implementing EventScorer.
- Produces: train_self_supervised(model, train_batches, validation_batches, config) -> TrainingReport.

- [ ] **Step 1: Write the failing critical memory-order tests**

    def test_tgn_scores_current_batch_before_memory_update() -> None:
        model = make_tgn(memory_spy=True)
        first, second = fixture_batches[:2]
        model.score_before_observe(first)
        assert model.memory_spy.observed_event_ids == ()
        model.observe(first)
        assert model.memory_spy.observed_event_ids == first.event_ids
        model.score_before_observe(second)
        assert model.memory_spy.observed_event_ids == first.event_ids

Add tests for future-prefix invariance, equal-timestamp shared memory, out-of-order rejection, label independence, frozen test weights, reset_state, finite scores, and checkpoint replay.

- [ ] **Step 2: Verify memory tests fail**

    uv run pytest tests/unit/models/test_tgn_memory.py -q

- [ ] **Step 3: Implement the four TGN pieces**

MessageEncoder combines authentication/logon embeddings, success, and causal numeric features. NodeMemory stores recent source/destination messages. TimeEncoder represents elapsed seconds. TemporalNeighbourEncoder aggregates a bounded recent-neighbour sample. LinkPredictor combines source/destination temporal embeddings and returns real-link logits.

score_before_observe reads memory and neighbour state without mutation. observe queues messages for every row in the equal-timestamp batch, then applies memory updates together. The no-memory, no-time, and no-edge-feature flags replace only the named component while preserving splits, event IDs, optimizer settings, and decoder size.

- [ ] **Step 4: Implement self-supervised training**

For each training batch, score true links and temporal negative destinations already visible before that batch. Optimize binary cross entropy, clip gradients, track validation link loss without labels, early-stop from validation loss, and restore the best checkpoint. Red-team labels are never passed into training.

- [ ] **Step 5: Write failing ablation-isolation tests**

Assert every ablation sees identical train/validation/test event ID hashes, seed, negative sequence, and threshold budget. Assert toggling no_time changes only the time encoder flag; equivalent checks apply to memory and edge features.

- [ ] **Step 6: Overfit and replay the fixture**

    uv run python scripts/train_model.py --config configs/dev.yaml --model tgn --max-steps 100
    uv run pytest tests/unit/models/test_tgn_memory.py tests/unit/models/test_tgn_ablations.py -q
    uv run pytest tests/integration/test_tgn_checkpoint_replay.py -q

Expected: finite loss, lower final than initial loss, deterministic checkpoint replay, and no ordering violations.

- [ ] **Step 7: Commit**

    git add src/latmove_tgn/features src/latmove_tgn/models src/latmove_tgn/training configs tests
    git commit -m "feat: add causal TGN and controlled ablations"

---

### Task 8: Reconstruct Paths and Evaluate Controlled Scenarios

**Files:**
- Create: src/latmove_tgn/paths/builder.py
- Create: src/latmove_tgn/paths/scoring.py
- Create: src/latmove_tgn/paths/explanations.py
- Create: src/latmove_tgn/datasets/base.py
- Create: src/latmove_tgn/datasets/scenario_adapter.py
- Create: src/latmove_tgn/evaluation/path_metrics.py
- Create: data/scenarios/controlled_auth.csv
- Create: data/scenarios/README.md
- Create: tests/unit/paths/test_builder.py
- Create: tests/unit/paths/test_scoring.py
- Create: tests/unit/datasets/test_scenario_adapter.py
- Create: tests/unit/evaluation/test_path_metrics.py

**Interfaces:**
- Produces: build_paths(alerts: Sequence[AlertEdge], config: PathConfig) -> list[SuspiciousPath].
- Produces: geometric_path_score(scores: Sequence[float]) -> float.
- Produces: ScenarioAdapter.events() and ground_truth_paths().
- Produces: leave_one_technique_out(events, held_out_technique).
- Produces: compute_path_metrics(predicted, truth) -> PathMetrics.

- [ ] **Step 1: Write failing path-rule tests**

Tests prove A->B, B->C, C->D forms one ordered path; A->B never joins X->Y or C->B; timestamps strictly increase; a gap equal to the limit is accepted and a larger gap rejected; cycles are rejected; only 2-5 hops return; duplicates and non-maximal prefixes are removed.

    def test_connected_alerts_form_one_maximal_path() -> None:
        paths = build_paths(
            alerts=[
                edge("e1", 10, "A", "B", 0.8),
                edge("e2", 20, "B", "C", 0.9),
                edge("e3", 30, "C", "D", 0.95),
            ],
            config=PathConfig(max_gap_seconds=10, min_hops=2, max_hops=5),
        )
        assert [path.event_ids for path in paths] == [("e1", "e2", "e3")]

- [ ] **Step 2: Implement bounded temporal beam search**

Sort alerts by timestamp and event ID. Extend only directionally connected, increasing-time, acyclic candidates within max gap. Keep the top beam_width candidates by score and deterministic tie-break. Return maximal deduplicated paths.

- [ ] **Step 3: Implement transparent scoring and explanations**

Geometric score is exp(mean(log(max(score, 1e-12)))). Also compute maximum and arithmetic mean for experiments. Explanation reason codes map only to actual features and include evidence values.

- [ ] **Step 4: Create and test controlled scenario data**

The CSV columns are event_id, scenario_id, technique, timestamp, source_user, source_host, destination_host, authentication_type, logon_type, success, is_malicious, path_id, and path_order. Include benign background plus multi-hop RDP, SMB, and WinRM scenarios. Document that it is controlled synthetic validation, not LANL.

Leave-one-technique-out tests ensure a held-out technique has no training/validation scenarios, every scenario stays in one split, and thresholds do not receive held-out scores or labels.

- [ ] **Step 5: Implement hand-calculated path metrics**

For true event IDs e1/e2/e3 and prediction e1/e2/e4, assert edge precision and recall both 2/3 and exact recovery false. Report scenario detection, true-edge coverage, predicted-path precision, exact path recovery, first-alert delay, and unseen-technique recall. LANL path metrics serialize as null with availability false.

- [ ] **Step 6: Run checks**

    uv run pytest tests/unit/paths tests/unit/datasets tests/unit/evaluation/test_path_metrics.py -q

- [ ] **Step 7: Commit**

    git add src/latmove_tgn/paths src/latmove_tgn/datasets src/latmove_tgn/evaluation data/scenarios tests
    git commit -m "feat: reconstruct and evaluate suspicious paths"

---

### Task 9: Orchestrate Experiments and Immutable Run Artifacts

**Files:**
- Create: src/latmove_tgn/evaluation/evaluator.py
- Create: src/latmove_tgn/evaluation/run_repository.py
- Create: src/latmove_tgn/evaluation/environment.py
- Create: scripts/train_model.py
- Create: scripts/evaluate_run.py
- Create: scripts/run_experiments.py
- Create: tests/integration/test_experiment_protocol.py
- Create: tests/integration/test_run_artifacts.py
- Create: tests/integration/test_synthetic_pipeline.py

**Interfaces:**
- Produces: run_experiment(config: AppConfig, model_name: str, seed: int) -> RunManifest.
- Produces: run_matrix(config: AppConfig) -> tuple[RunManifest, ...].
- Produces: immutable artifacts/runs/{run_id} package.

- [ ] **Step 1: Write the failing experiment-order spy test**

Assert:

1. vocabulary/scaler fit receives training IDs only;
2. model fit receives training IDs only;
3. early stopping receives validation features without labels;
4. threshold selection receives validation scores only;
5. test replay is chronological;
6. test labels are passed only to compute_event_metrics;
7. model parameter hashes do not change during test replay.

- [ ] **Step 2: Verify failure and implement orchestration**

    uv run pytest tests/integration/test_experiment_protocol.py -q

Build deterministic run IDs from dataset fingerprint, config fingerprint, model, seed, and code revision. Refuse to overwrite a completed mismatched run. Write into an adjacent staging directory and atomically rename after validation.

- [ ] **Step 3: Save and validate a complete run**

Each run contains config.yaml, manifest.json, environment.json, checkpoint/, scores.parquet, alerts.parquet, paths.json, event_metrics.json, path_metrics.json, timing.json, memory.json, and validation.json. Manifest fields include model, dataset hash, split times, event-ID hashes, feature version, threshold, alert budget, seed, Git revision, dependency versions, device, and artifact hashes.

- [ ] **Step 4: Test the full controlled pipeline**

Run rarity and TGN on fixture/controlled data. Assert preprocessing IDs equal score IDs, alerts derive from score >= threshold, path event IDs refer to alerts, all JSON schemas validate, and replay from checkpoint reproduces the next score.

- [ ] **Step 5: Run integration checks**

    uv run pytest tests/integration/test_experiment_protocol.py tests/integration/test_run_artifacts.py tests/integration/test_synthetic_pipeline.py -q
    uv run python scripts/run_experiments.py --config configs/dev.yaml

- [ ] **Step 6: Commit**

    git add src/latmove_tgn/evaluation scripts tests/integration
    git commit -m "feat: orchestrate reproducible experiment runs"

---

### Task 10: Generate and Regenerate Paper-Ready Results

**Files:**
- Create: src/latmove_tgn/reporting/aggregate.py
- Create: src/latmove_tgn/reporting/tables.py
- Create: src/latmove_tgn/reporting/figures.py
- Create: src/latmove_tgn/reporting/summary.py
- Create: src/latmove_tgn/reporting/validate.py
- Create: scripts/build_results.py
- Create: tests/unit/reporting/test_aggregate.py
- Create: tests/unit/reporting/test_tables.py
- Create: tests/integration/test_results_regeneration.py

**Interfaces:**
- Produces: aggregate_runs(run_dirs: Sequence[Path]) -> AggregatedResults.
- Produces: build_results(run_root: Path, output_dir: Path) -> ResultsManifest.
- Produces: validate_results(output_dir: Path) -> ValidationReport.

- [ ] **Step 1: Write failing aggregation tests**

For seed F1 values 0.70, 0.80, and 0.90, assert mean 0.80 and sample standard deviation 0.10. Assert the best-model marker is derived independently per metric, lower-is-better for false alerts, delay, runtime, and memory, and higher-is-better for precision/recall/F1/PR-AUC/path coverage.

- [ ] **Step 2: Implement typed aggregation**

Require all configured model/seed combinations. Reject mismatched dataset hashes, split hashes, alert budgets, feature versions, or missing artifacts. Preserve each seed value and calculate count, mean, sample standard deviation, min, max, and deterministic bootstrap confidence intervals with a recorded reporting seed.

- [ ] **Step 3: Write failing table and integrity tests**

Assert comparison.csv, comparison.md, and comparison.tex contain the same numbers and model order. Assert LANL path cells say unavailable rather than zero. Assert no summary sentence says TGN is better unless the corresponding aggregate and confidence comparison supports it.

- [ ] **Step 4: Implement tables, figures, and factual summaries**

Generate dataset statistics; LANL event comparison; controlled unseen-technique/path comparison; TGN ablation; runtime/memory tables; per-seed appendix; PR curves; F1/PR-AUC/false-alert comparisons; path coverage/delay; ablation deltas; and runtime/memory plots. Save figures as PNG at 300 DPI and vector PDF. Use fixed styles, axes, model order, and color mapping.

- [ ] **Step 5: Write the failing delete-and-regenerate integration test**

Copy fixture run artifacts into a temporary run root, build results, hash every generated file, delete the complete output directory, rebuild it, and assert identical logical manifests and content hashes except the explicitly excluded generated_at timestamp. Corrupt one input metric and assert atomic generation leaves no final output directory.

- [ ] **Step 6: Implement atomic results generation**

Build in results.staging-{process_id}, validate required paths and cross-file hashes, write results/README.md, manifest.json, dataset_statistics.csv, per_seed/, tables/, figures/, summary.json, summary.md, and limitations.md, then atomically replace results. Never copy prewritten metrics.

- [ ] **Step 7: Run reporting gates**

    uv run pytest tests/unit/reporting tests/integration/test_results_regeneration.py -q
    uv run python scripts/build_results.py --run-root artifacts/runs --output results

- [ ] **Step 8: Commit**

    git add src/latmove_tgn/reporting scripts/build_results.py tests
    git commit -m "feat: generate reproducible paper-ready results"

---

### Task 11: Serve Saved Runs Through a Read-Only FastAPI API

**Files:**
- Create: src/latmove_tgn/api/app.py
- Create: src/latmove_tgn/api/schemas.py
- Create: src/latmove_tgn/api/repository.py
- Create: src/latmove_tgn/api/routes.py
- Create: contracts/examples/attack-path.json
- Create: tests/integration/test_api_contract.py

**Interfaces:**
- Produces: GET /health.
- Produces: GET /api/v1/runs.
- Produces: GET /api/v1/runs/{run_id}/summary.
- Produces: GET /api/v1/runs/{run_id}/events?from_seconds=&to_seconds=.
- Produces: GET /api/v1/runs/{run_id}/paths.
- Produces: GET /api/v1/results/comparison.

- [ ] **Step 1: Write failing API contract tests**

Use FastAPI TestClient against fixture artifacts. Assert health status, deterministic run ordering, [from,to) event filtering, empty windows return [], unavailable runs return 404, corrupt artifacts return 422 without stack traces, and API calls never alter artifact mtimes or hashes.

Each event response includes event_id, timestamp_seconds, source, destination, anomaly_score, threshold, is_alert, model_version, and run_id. is_alert equals anomaly_score >= threshold. Each path is chronological and directionally connected.

- [ ] **Step 2: Verify tests fail**

    uv run pytest tests/integration/test_api_contract.py -q

- [ ] **Step 3: Implement schema and repository**

Pydantic response models validate finite [0,1] scores, connected paths, and non-negative LANL-relative seconds. Repository methods use DuckDB/Polars to read only required columns and never import models or trainers. Cache only immutable manifest metadata.

- [ ] **Step 4: Implement routes and OpenAPI validation**

Map missing data to 404, invalid windows to 400, and integrity failures to 422. Ensure from_seconds < to_seconds. Export contracts/examples/attack-path.json from a real validated fixture response.

- [ ] **Step 5: Run checks**

    uv run pytest tests/integration/test_api_contract.py -q
    uv run python -c "from latmove_tgn.api.app import app; assert app.openapi()['info']['title']"

- [ ] **Step 6: Commit**

    git add src/latmove_tgn/api contracts tests/integration/test_api_contract.py
    git commit -m "feat: serve immutable research runs"

---

### Task 12: Build the Next.js Research Replay Dashboard

**Files:**
- Create: dashboard/package.json
- Create: dashboard/app/layout.tsx
- Create: dashboard/app/page.tsx
- Create: dashboard/app/runs/[runId]/page.tsx
- Create: dashboard/components/RunSelector.tsx
- Create: dashboard/components/MetricCards.tsx
- Create: dashboard/components/ComparisonTable.tsx
- Create: dashboard/components/ResultCharts.tsx
- Create: dashboard/components/AlertTable.tsx
- Create: dashboard/components/EventTimeline.tsx
- Create: dashboard/components/NetworkGraph.tsx
- Create: dashboard/components/ReplayControls.tsx
- Create: dashboard/components/EvidencePanel.tsx
- Create: dashboard/lib/api.ts
- Create: dashboard/lib/contracts.ts
- Create: dashboard/lib/time.ts
- Create: dashboard/lib/__tests__/contracts.test.ts
- Create: dashboard/lib/__tests__/time.test.ts
- Create: dashboard/e2e/replay.spec.ts

**Interfaces:**
- Consumes: FastAPI endpoints from Task 11.
- Produces: local saved-run comparison and attack-path replay UI.

- [ ] **Step 1: Scaffold only the test harness and write failing contract tests**

Use Next.js App Router, TypeScript strict mode, Vitest, Testing Library, and Playwright. Zod tests reject scores outside [0,1], disconnected path hops, missing run/model identifiers, negative timestamp seconds, and comparison rows missing seeds.

- [ ] **Step 2: Write failing time and score display tests**

Assert 0.9 renders as 90.0%, LANL second 151648 remains a relative duration rather than a Unix 1970 date, [from,to) query parameters remain integers, and the right boundary is excluded.

- [ ] **Step 3: Implement the API client and shell**

Use NEXT_PUBLIC_API_BASE_URL defaulting to http://127.0.0.1:8000. Parse every response through Zod. Show explicit loading, error, corrupt-artifact, and empty states.

- [ ] **Step 4: Build comparison-first components**

The landing page shows dataset/run metadata, metric cards, the model comparison table, seed variability, PR curves, ablation chart, and runtime/memory chart. It labels LANL and controlled scenario sections separately and includes threshold/alert-budget context.

- [ ] **Step 5: Build replay components**

Run/model selector drives an event timeline and Cytoscape graph. Play, pause, reset, speed, time range, host, and minimum-risk filters use [from,to) API queries. Selecting an alert highlights its exact ordered event IDs and opens evidence values. Paths use ordered arrows and do not infer missing hops.

- [ ] **Step 6: Write and pass end-to-end tests**

Playwright tests prove run selection, score formatting, time handling, empty state, time filtering, alert selection, ordered path highlighting, threshold visibility, and comparison table rendering against a deterministic mocked API.

Run:

    cd dashboard
    npm.cmd install
    npm.cmd run test -- --run
    npm.cmd run build
    npm.cmd run test:e2e

- [ ] **Step 7: Commit**

    git add dashboard
    git commit -m "feat: add research comparison and replay dashboard"

---

### Task 13: Add One-Command Orchestration and Detailed Documentation

**Files:**
- Create: run_project.ps1
- Create: start_app.ps1
- Create: verify_project.ps1
- Create: README.md
- Create: results/README.md
- Create: docs/dataset-protocol.md
- Create: docs/experiment-protocol.md
- Create: docs/results-guide.md
- Create: docs/troubleshooting.md
- Create: docs/references.bib
- Create: tests/integration/test_powershell_entrypoints.py

**Interfaces:**
- Produces: .\run_project.ps1 [-Config configs/paper.yaml] [-ReuseArtifacts] [-SkipDownload].
- Produces: .\start_app.ps1.
- Produces: .\verify_project.ps1.

- [ ] **Step 1: Write failing PowerShell entry-point tests**

Parse each script with the PowerShell AST and assert zero syntax errors. Run run_project.ps1 with development config and a temporary project-data root. Assert it creates valid run artifacts and results. Delete results and rerun; assert regenerated tables and figures pass validate_results.

- [ ] **Step 2: Implement run_project.ps1**

The script:

1. resolves paths relative to its own location;
2. checks uv, Node, npm, Git, free disk, and supported GPU/CPU;
3. installs/syncs Python and dashboard dependencies when missing;
4. requests LANL_DOWNLOAD_EMAIL only if raw downloads are absent;
5. downloads with resume unless -SkipDownload;
6. preprocesses/audits when source/config hashes changed;
7. runs every configured model, seed, budget, and ablation;
8. rebuilds results from artifacts;
9. validates results and returns non-zero on any gap.

Do not print or persist the email. Support -Config configs/dev.yaml for fast fixture regeneration and default to configs/paper.yaml.

- [ ] **Step 3: Implement start_app.ps1**

Start uvicorn at 127.0.0.1:8000 and Next.js at 127.0.0.1:3000 as child processes with hidden helper windows, wait for both health endpoints, print URLs, forward Ctrl+C, and stop both children on exit.

- [ ] **Step 4: Implement verify_project.ps1**

Run Python tests, data-quality tests, Ruff, mypy, dashboard unit tests, dashboard build, Playwright, development experiment, API smoke, and result-regeneration test. Capture a timestamped verification report under artifacts/verification rather than results.

- [ ] **Step 5: Write the root README**

Document:

- project purpose and honest research claim;
- exact Windows prerequisites and automatic setup;
- official LANL source, license, field schema, download size, and citation;
- quick development run and full paper run;
- how to delete and regenerate results;
- model descriptions and fair-comparison protocol;
- directory map and architecture;
- result table/figure meanings;
- API/dashboard startup and interactions;
- controlled scenario distinction;
- reproducibility, seeds, thresholds, ablations, hardware, and runtimes;
- troubleshooting for interrupted downloads, low disk, CUDA fallback, OneDrive locks, and corrupt artifacts;
- limitations and ethical scope.

- [ ] **Step 6: Run entry-point verification**

    uv run pytest tests/integration/test_powershell_entrypoints.py -q
    powershell -NoProfile -ExecutionPolicy Bypass -File .\run_project.ps1 -Config configs/dev.yaml -SkipDownload
    powershell -NoProfile -ExecutionPolicy Bypass -File .\verify_project.ps1

- [ ] **Step 7: Commit**

    git add run_project.ps1 start_app.ps1 verify_project.ps1 README.md results docs tests
    git commit -m "docs: add one-command research workflow"

---

### Task 14: Download LANL, Run the Paper Matrix, and Validate Final Deliverables

**Files:**
- Generate ignored: data/raw/lanl/auth.txt.gz
- Generate ignored: data/raw/lanl/redteam.txt.gz
- Generate ignored: data/processed/lanl/
- Generate ignored: artifacts/runs/
- Generate and track: results/
- Modify if verified evidence requires correction: README.md

**Interfaces:**
- Consumes: all prior tasks.
- Produces: complete local prototype, paper-ready results, and fresh verification evidence.

- [ ] **Step 1: Run complete tests before large-data work**

    powershell -NoProfile -ExecutionPolicy Bypass -File .\verify_project.ps1

Expected: Python tests, frontend tests/build, fixture pipeline, API smoke, and regeneration tests all exit zero.

- [ ] **Step 2: Download only the approved official files**

Set LANL_DOWNLOAD_EMAIL for the current process without writing it to disk, then run:

    uv run python scripts/download_lanl.py --files auth.txt.gz redteam.txt.gz

Confirm final filenames exist, no .part files remain, gzip integrity passes, sizes are plausible, and SHA-256 receipts are recorded without email.

- [ ] **Step 3: Preprocess and audit the research subset**

    uv run python scripts/preprocess_lanl.py --config configs/paper.yaml
    uv run python scripts/audit_dataset.py --config configs/paper.yaml

Do not start training unless exact label matches, split isolation, temporal ordering, causal-feature checks, and dataset fingerprint validation pass.

- [ ] **Step 4: Execute the full comparison matrix**

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run_project.ps1 -Config configs/paper.yaml -SkipDownload

This runs rarity, Isolation Forest, GRU, GraphSAGE, TGN, TGN ablations, seeds 42/43/44, configured alert budgets, and LANL event evaluation. The originally planned controlled-scenario path/unseen-technique evaluation was not implemented or executed. Record actual duration, peak memory, device, failures, and retries.

- [ ] **Step 5: Inspect research claims against generated numbers**

Programmatically verify every sentence in results/summary.md against summary.json. If TGN is not best on a metric, preserve the outcome and describe the supported trade-off. Never edit metric values manually. Confirm every model/seed row is present or explicitly marked failed with evidence.

- [ ] **Step 6: Prove clean results regeneration**

Move the existing results directory to a timestamped backup under artifacts/verification, run the main paper command, validate regenerated results, compare logical manifests, then remove the backup only after equality is established.

Run:

    powershell -NoProfile -ExecutionPolicy Bypass -File .\run_project.ps1 -Config configs/paper.yaml -SkipDownload -ReuseArtifacts
    uv run python scripts/build_results.py --validate-only --output results

- [ ] **Step 7: Perform fresh final verification**

    uv run pytest -q
    uv run ruff check src tests
    uv run mypy src
    cd dashboard
    npm.cmd run test -- --run
    npm.cmd run build
    npm.cmd run test:e2e
    cd ..
    powershell -NoProfile -ExecutionPolicy Bypass -File .\verify_project.ps1

Record exact counts and exit codes in the final handoff.

- [ ] **Step 8: Review version control and commit final generated research package**

Confirm no raw data, processed data, secrets, checkpoints, node_modules, or partial downloads are staged. Confirm results contain only reproducible paper artifacts and no email. Then:

    git add README.md results docs
    git commit -m "results: publish reproducible TGNN comparison"

## Plan Self-Review Checklist

- Every approved specification section maps to at least one task.
- Every production behaviour starts with a failing test.
- The official LANL download is isolated from credentials and supports resume.
- Data leakage tests cover splits, features, thresholds, labels, memory, and test weights.
- LANL and controlled-scenario claims remain distinct.
- Model comparison includes traditional, sequence, static-graph, and temporal-graph approaches.
- Results regenerate from artifacts and can recompute experiments from the main command.
- Tables, figures, summaries, and claims are derived rather than handwritten.
- API/dashboard remain read-only.
- Final completion requires fresh backend, frontend, data, experiment, and regeneration evidence.
