# TGNN Lateral Movement Detection Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox ([ ]) syntax for tracking.

**Goal:** Build a reproducible research prototype that learns normal host-to-host authentication behaviour, scores unusual temporal edges, joins suspicious edges into ordered attack paths, and replays saved results in a dashboard.

**Architecture:** Authentication events are streamed into chronological Parquet partitions. All models implement one event-scoring contract so that an event is scored before it updates temporal state. Saved scores feed a constrained path builder, research evaluation, a read-only FastAPI service, and a Next.js replay dashboard.

**Tech Stack:** Python 3.11, Polars, PyArrow, DuckDB, NumPy, scikit-learn, XGBoost, PyTorch, PyTorch Geometric, FastAPI, Pydantic, PyYAML, Typer, pytest, Ruff, Next.js, TypeScript, Cytoscape.js, Recharts, TanStack Query, Zod, Vitest, and Playwright.

## Global Constraints

- Version one uses LANL authentication events only. Flow, DNS, process and live packet capture are excluded.
- Begin with 20-100 fixture events. Do not load the complete LANL data until the fixture pipeline passes end to end.
- Training, validation and test data are separated only by time. Never randomly split or shuffle events.
- Use [0, end) time windows. Events with the same timestamp stay in the same split and are scored atomically.
- Calculate an event's features and score before updating feature state or TGN memory with that event.
- Fit vocabularies, scalers, thresholds and hyperparameters using training/validation data only.
- Test labels are supplied only to metric functions. They never affect inference, memory updates or thresholds.
- Do not downsample easy benign users from the final test set.
- Use TGN as the primary temporal model. TGAT is optional and outside the core implementation.
- LANL supports event-level red-team evaluation, not attack-family or complete path ground truth.
- Genuine path and leave-one-technique-out metrics require a separate scenario-labelled adapter.
- The dashboard reads saved experiment artifacts. It does not train models or inspect live traffic.
- Raw data, processed data, checkpoints and large run outputs are excluded from Git.
- Run every stochastic model with at least three seeds and record configuration, seed and software versions.

---

## Plain-Language Build Order

1. Make the empty project start.
2. Create a tiny fake authentication log whose correct answer is known.
3. Read and label that tiny log.
4. Split it by time without leakage.
5. Calculate only past-looking features.
6. Establish simple baselines.
7. Implement TGN and prove score-before-update behaviour.
8. Convert suspicious edges into valid time-ordered paths.
9. Add fair metrics and repeatable experiments.
10. Expose saved results through an API and replay them in a dashboard.
11. Add a scenario-labelled dataset adapter for genuinely unseen techniques.

## Repository Map

    tgn-lateral-movement/
    |-- README.md
    |-- pyproject.toml
    |-- .gitignore
    |-- .env.example
    |-- configs/
    |   |-- dev.yaml
    |   |-- lanl_full.yaml
    |   +-- models/
    |       |-- rarity.yaml
    |       |-- isolation_forest.yaml
    |       |-- gru.yaml
    |       |-- graphsage.yaml
    |       +-- tgn.yaml
    |-- contracts/
    |   +-- examples/attack-path.json
    |-- data/
    |   |-- raw/lanl/
    |   |-- processed/lanl/
    |   +-- samples/
    |-- artifacts/runs/
    |-- src/latmove_tgn/
    |   |-- __init__.py
    |   |-- cli.py
    |   |-- config.py
    |   |-- contracts.py
    |   |-- data/
    |   |   |-- lanl_parser.py
    |   |   |-- labels.py
    |   |   |-- splits.py
    |   |   |-- preprocess.py
    |   |   |-- loader.py
    |   |   +-- audit.py
    |   |-- features/
    |   |   |-- causal_features.py
    |   |   +-- message_encoder.py
    |   |-- models/
    |   |   |-- base.py
    |   |   |-- rarity.py
    |   |   |-- feature_models.py
    |   |   |-- gru.py
    |   |   |-- graphsage.py
    |   |   |-- tgn.py
    |   |   +-- registry.py
    |   |-- training/
    |   |   |-- negative_sampling.py
    |   |   |-- trainer.py
    |   |   +-- checkpoint.py
    |   |-- paths/
    |   |   |-- builder.py
    |   |   |-- scoring.py
    |   |   +-- explanations.py
    |   |-- evaluation/
    |   |   |-- thresholds.py
    |   |   |-- event_metrics.py
    |   |   |-- path_metrics.py
    |   |   |-- evaluator.py
    |   |   +-- reports.py
    |   |-- datasets/
    |   |   |-- base.py
    |   |   +-- scenario_adapter.py
    |   +-- api/
    |       |-- app.py
    |       |-- schemas.py
    |       |-- repository.py
    |       +-- routes.py
    |-- scripts/
    |   |-- preprocess_lanl.py
    |   |-- audit_dataset.py
    |   |-- train_model.py
    |   |-- evaluate_run.py
    |   +-- export_openapi.py
    |-- tests/
    |   |-- fixtures/
    |   |-- unit/
    |   |-- integration/
    |   +-- data_quality/
    +-- dashboard/
        |-- app/
        |-- components/
        |-- lib/
        |-- e2e/
        +-- package.json

---

### Task 1: Scaffold a Testable Python Project

**Files:**
- Create: pyproject.toml
- Create: .gitignore
- Create: README.md
- Create: src/latmove_tgn/__init__.py
- Create: src/latmove_tgn/cli.py
- Create: tests/unit/test_smoke.py

**Interfaces:**
- Produces: importable package latmove_tgn and command python -m latmove_tgn.cli

- [ ] **Step 1: Write the failing smoke test**

    from typer.testing import CliRunner
    from latmove_tgn import __version__
    from latmove_tgn.cli import app

    def test_package_and_cli_start() -> None:
        assert __version__ == "0.1.0"
        result = CliRunner().invoke(app, ["version"])
        assert result.exit_code == 0
        assert result.stdout.strip() == "0.1.0"

- [ ] **Step 2: Run the test and confirm the package does not exist**

    python -m pytest tests/unit/test_smoke.py -q

Expected: collection fails because latmove_tgn is not importable.

- [ ] **Step 3: Add the package and CLI**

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

- [ ] **Step 4: Configure dependencies and test discovery**

Use this minimum project configuration, then lock the resolved dependency versions:

    [project]
    name = "latmove-tgn"
    version = "0.1.0"
    requires-python = ">=3.11,<3.13"
    dependencies = [
      "duckdb",
      "fastapi",
      "numpy",
      "polars",
      "pyarrow",
      "pydantic",
      "pyyaml",
      "scikit-learn",
      "torch",
      "torch-geometric",
      "typer",
      "uvicorn",
      "xgboost",
    ]

    [project.optional-dependencies]
    dev = ["httpx", "mypy", "pytest", "pytest-cov", "ruff"]

    [tool.pytest.ini_options]
    pythonpath = ["src"]
    testpaths = ["tests"]

- [ ] **Step 5: Run checks**

    python -m pytest tests/unit/test_smoke.py -q
    ruff check src tests

Expected: both commands pass.

- [ ] **Step 6: Commit**

    git add pyproject.toml .gitignore README.md src tests
    git commit -m "chore: scaffold temporal graph project"

---

### Task 2: Define Configuration and Shared Contracts

**Files:**
- Create: src/latmove_tgn/config.py
- Create: src/latmove_tgn/contracts.py
- Create: configs/dev.yaml
- Test: tests/unit/test_config.py
- Test: tests/unit/test_contracts.py

**Interfaces:**
- Produces: AppConfig, EventBatch, AlertEdge, SuspiciousPath
- Consumes: none

- [ ] **Step 1: Test configuration defaults and validation**

    from latmove_tgn.config import AppConfig

    def test_dev_boundaries_end_before_first_lanl_redteam_event() -> None:
        config = AppConfig()
        assert config.split.train_end == 115_200
        assert config.split.validation_end == 147_600
        assert config.split.train_end < config.split.validation_end
        assert config.path.min_hops == 2
        assert config.path.max_hops == 5

- [ ] **Step 2: Implement typed configuration**

    from pydantic import BaseModel, Field, model_validator

    class SplitConfig(BaseModel):
        train_end: int = 115_200
        validation_end: int = 147_600

        @model_validator(mode="after")
        def ordered(self):
            if self.train_end >= self.validation_end:
                raise ValueError("train_end must be before validation_end")
            return self

    class PathConfig(BaseModel):
        edge_threshold: float = Field(default=0.8, ge=0.0, le=1.0)
        max_gap_seconds: int = Field(default=1_800, gt=0)
        min_hops: int = Field(default=2, ge=2)
        max_hops: int = Field(default=5, ge=2)
        beam_width: int = Field(default=20, gt=0)

    class AppConfig(BaseModel):
        split: SplitConfig = Field(default_factory=SplitConfig)
        path: PathConfig = Field(default_factory=PathConfig)
        seed: int = 42

configs/dev.yaml must override the large-data boundaries for the tiny fixture:

    split:
      train_end: 15
      validation_end: 20
    path:
      edge_threshold: 0.8
      max_gap_seconds: 30
      min_hops: 2
      max_hops: 5
      beam_width: 10
    seed: 42

- [ ] **Step 3: Define shared immutable records**

    from dataclasses import dataclass
    from pathlib import Path
    from torch import Tensor

    @dataclass(frozen=True)
    class EventBatch:
        event_id: Tensor
        timestamp: Tensor
        source: Tensor
        destination: Tensor
        message: Tensor
        label: Tensor

    @dataclass(frozen=True)
    class AlertEdge:
        event_id: int
        timestamp: int
        source: int
        destination: int
        score: float

    @dataclass(frozen=True)
    class SuspiciousPath:
        event_ids: tuple[int, ...]
        nodes: tuple[int, ...]
        start_time: int
        end_time: int
        score: float

    @dataclass(frozen=True)
    class GroundTruthPath:
        scenario_id: str
        technique: str
        event_ids: tuple[int, ...]
        start_time: int

    @dataclass(frozen=True)
    class DatasetManifest:
        dataset_name: str
        output_dir: Path
        event_count: int
        split_counts: dict[str, int]
        labelled_event_count: int

    @dataclass(frozen=True)
    class RunManifest:
        run_id: str
        run_dir: Path
        model_name: str
        seed: int
        threshold: float

    @dataclass(frozen=True)
    class AuditReport:
        passed: bool
        errors: tuple[str, ...]
        split_counts: dict[str, int]
        label_counts: dict[str, int]

EventBatch timestamps must be non-decreasing, and all rows with one timestamp must be passed in one batch.

- [ ] **Step 4: Run focused tests**

    python -m pytest tests/unit/test_config.py tests/unit/test_contracts.py -q

- [ ] **Step 5: Commit**

    git add configs src/latmove_tgn/config.py src/latmove_tgn/contracts.py tests/unit
    git commit -m "feat: define project configuration and contracts"

---

### Task 3: Create a Tiny LANL-Like Fixture and Parser

**Files:**
- Create: tests/fixtures/auth_small.txt
- Create: tests/fixtures/redteam_small.txt
- Create: src/latmove_tgn/data/lanl_parser.py
- Test: tests/unit/data/test_lanl_parser.py

**Interfaces:**
- Produces: iter_auth_events(path) -> Iterator[dict[str, object]]
- Produces: read_redteam_keys(path) -> set[tuple[int, str, str, str]]

- [ ] **Step 1: Add a hand-checkable fixture**

auth_small.txt must contain at least:

    10,U1@DOM1,U1@DOM1,C1,C2,Kerberos,Network,LogOn,Success
    17,U8@DOM1,U8@DOM1,C8,C7,Kerberos,Network,LogOn,Success
    20,U2@DOM1,U2@DOM1,C2,C3,NTLM,Network,LogOn,Success
    30,U3@DOM1,U3@DOM1,C3,C4,NTLM,Network,LogOn,Success
    40,U4@DOM1,U4@DOM1,C9,C9,Negotiate,Service,LogOn,Success

redteam_small.txt must contain:

    20,U2@DOM1,C2,C3
    30,U3@DOM1,C3,C4

- [ ] **Step 2: Write parser tests**

    from pathlib import Path
    from latmove_tgn.data.lanl_parser import iter_auth_events, read_redteam_keys

    FIXTURES = Path("tests/fixtures")

    def test_parser_uses_documented_columns() -> None:
        rows = list(iter_auth_events(FIXTURES / "auth_small.txt"))
        assert rows[0]["timestamp"] == 10
        assert rows[0]["source_user"] == "U1@DOM1"
        assert rows[0]["source_host"] == "C1"
        assert rows[0]["destination_host"] == "C2"
        assert rows[0]["success"] is True

    def test_redteam_key_has_all_four_fields() -> None:
        keys = read_redteam_keys(FIXTURES / "redteam_small.txt")
        assert (20, "U2@DOM1", "C2", "C3") in keys

- [ ] **Step 3: Implement streaming CSV parsing**

Use Python's csv.reader so the complete authentication file is never loaded into RAM. Open paths ending in .gz with gzip.open(path, "rt", newline=""); open plain fixtures normally. Reject rows that do not contain exactly nine authentication fields. Convert timestamp to seconds and success to a boolean.

- [ ] **Step 4: Run the parser tests**

    python -m pytest tests/unit/data/test_lanl_parser.py -q

- [ ] **Step 5: Commit**

    git add src/latmove_tgn/data tests/fixtures tests/unit/data
    git commit -m "feat: parse LANL authentication and redteam events"

---

### Task 4: Join Labels Exactly and Prevent Row Duplication

**Files:**
- Create: src/latmove_tgn/data/labels.py
- Test: tests/unit/data/test_label_join.py

**Interfaces:**
- Consumes: authentication rows and red-team keys from Task 3
- Produces: label_event(event, keys) -> int
- Produces: validate_label_manifest(event_count, labelled_count, matched_keys)

- [ ] **Step 1: Write the critical label tests**

    def test_exact_event_is_labelled() -> None:
        assert label_event(event_at_20, redteam_keys) == 1

    def test_nearby_event_is_not_labelled() -> None:
        changed_time = {**event_at_20, "timestamp": 21}
        assert label_event(changed_time, redteam_keys) == 0

    def test_label_join_does_not_duplicate_events() -> None:
        labelled = label_events(events, redteam_keys)
        assert len(labelled) == len(events)
        assert sum(row["label"] for row in labelled) == 2

- [ ] **Step 2: Implement exact matching**

    def event_key(event: dict[str, object]) -> tuple[int, str, str, str]:
        return (
            int(event["timestamp"]),
            str(event["source_user"]),
            str(event["source_host"]),
            str(event["destination_host"]),
        )

    def label_event(event, redteam_keys) -> int:
        return int(event_key(event) in redteam_keys)

The manifest validator must fail when a red-team key matches zero or more than one authentication event.

- [ ] **Step 3: Run tests**

    python -m pytest tests/unit/data/test_label_join.py -q

- [ ] **Step 4: Commit**

    git add src/latmove_tgn/data/labels.py tests/unit/data/test_label_join.py
    git commit -m "feat: attach exact LANL redteam labels"

---

### Task 5: Make Leakage-Safe Chronological Splits

**Files:**
- Create: src/latmove_tgn/data/splits.py
- Test: tests/unit/data/test_temporal_split.py

**Interfaces:**
- Produces: assign_split(timestamp, SplitConfig) -> Literal["train", "validation", "test"]
- Produces: validate_split_manifest(frame) -> None

- [ ] **Step 1: Test strict half-open windows**

    def test_boundaries_are_half_open() -> None:
        config = SplitConfig(train_end=20, validation_end=30)
        assert assign_split(19, config) == "train"
        assert assign_split(20, config) == "validation"
        assert assign_split(29, config) == "validation"
        assert assign_split(30, config) == "test"

    def test_no_event_ids_overlap() -> None:
        train, validation, test = split_events(events, config)
        assert set(train.event_id).isdisjoint(validation.event_id)
        assert set(train.event_id).isdisjoint(test.event_id)
        assert set(validation.event_id).isdisjoint(test.event_id)

- [ ] **Step 2: Implement deterministic splitting**

    def assign_split(timestamp: int, config: SplitConfig) -> str:
        if timestamp < config.train_end:
            return "train"
        if timestamp < config.validation_end:
            return "validation"
        return "test"

Validation must fail if train or validation contains a published malicious label, if timestamps overlap, or if identical timestamps are assigned to different splits.

- [ ] **Step 3: Prove row-order independence**

Add a test that shuffles fixture rows, runs the splitter, and compares event-id-to-split mappings with the original input.

- [ ] **Step 4: Run tests and commit**

    python -m pytest tests/unit/data/test_temporal_split.py -q
    git add src/latmove_tgn/data/splits.py tests/unit/data/test_temporal_split.py
    git commit -m "feat: add chronological dataset splits"

---

### Task 6: Calculate Past-Only Features

**Files:**
- Create: src/latmove_tgn/features/causal_features.py
- Test: tests/unit/features/test_causal_features.py

**Interfaces:**
- Produces: CausalFeatureState.transform(event) -> np.ndarray
- Produces: CausalFeatureState.update(event) -> None
- Contract: transform is always called before update

- [ ] **Step 1: Test that the future cannot change the past**

    def test_future_events_do_not_change_past_features() -> None:
        prefix_features = calculate_features(events[:3])
        full_features = calculate_features(events[:3] + future_events)
        np.testing.assert_allclose(prefix_features, full_features[:3])

    def test_same_timestamp_events_do_not_see_each_other() -> None:
        state = CausalFeatureState()
        first, second = two_events_at_time_20
        first_features = state.transform(first)
        second_features = state.transform(second)
        assert first_features.tolist() == second_features.tolist()

- [ ] **Step 2: Implement the initial feature state**

For each source, destination and pair, maintain only information observed earlier:

- source events in the previous hour;
- distinct destinations in the previous hour;
- destination events in the previous hour;
- source failures and total attempts in the previous hour;
- pair count before the current event;
- last timestamp for the source and pair.

The feature vector order is fixed:

    [
        seconds_since_source,
        seconds_since_pair,
        source_events_1h,
        source_unique_destinations_1h,
        destination_events_1h,
        source_failure_rate_1h,
        pair_seen_count,
        is_new_pair,
        current_event_is_failure,
    ]

- [ ] **Step 3: Process timestamp groups atomically**

Calculate transform for every event at timestamp t, save the results, and only then call update for those events. This prevents same-time events from revealing one another.

- [ ] **Step 4: Run tests and commit**

    python -m pytest tests/unit/features/test_causal_features.py -q
    git add src/latmove_tgn/features tests/unit/features
    git commit -m "feat: add causal authentication features"

---

### Task 7: Stream Preprocessing into Partitioned Parquet

**Files:**
- Create: src/latmove_tgn/data/preprocess.py
- Create: scripts/preprocess_lanl.py
- Create: src/latmove_tgn/data/loader.py
- Create: configs/lanl_full.yaml
- Test: tests/integration/test_preprocess_fixture.py

**Interfaces:**
- Consumes: parser, labels, splits and causal feature state
- Produces: preprocess_lanl(config) -> DatasetManifest
- Produces: Parquet partitions and manifest.json

- [ ] **Step 1: Define the processed event schema**

Every row must contain:

    event_id
    timestamp
    source_host_id
    destination_host_id
    user_id
    authentication_type_id
    logon_type_id
    orientation_id
    success
    feature_0 through feature_8
    label
    split

- [ ] **Step 2: Write an end-to-end fixture test**

The test runs preprocessing on auth_small.txt and asserts:

- five input rows produce four cross-host rows;
- two rows receive label 1;
- output timestamps are non-decreasing;
- manifest counts equal Parquet counts;
- event IDs are unique;
- no train/validation row is malicious.

- [ ] **Step 3: Implement bounded-memory output**

Buffer a fixed number of processed rows, convert the buffer to a PyArrow table, and write one Parquet part. Store category vocabularies fitted using the training period; later unseen categories map to UNK. Keep host identifiers stable, but record whether each host was first seen in train, validation or test.

Expected output:

    data/processed/lanl/
    |-- events/split=train/part-00000.parquet
    |-- events/split=validation/part-00000.parquet
    |-- events/split=test/part-00000.parquet
    |-- vocab/hosts.json
    |-- vocab/categories.json
    |-- manifest.json
    +-- config.yaml

- [ ] **Step 4: Run the sample before touching full LANL**

    python scripts/preprocess_lanl.py --config configs/dev.yaml
    python -m pytest tests/integration/test_preprocess_fixture.py -q

- [ ] **Step 5: Commit**

    git add configs src/latmove_tgn/data scripts tests/integration
    git commit -m "feat: build streaming LANL preprocessing pipeline"

---

### Task 8: Add a Dataset Audit Gate

**Files:**
- Create: src/latmove_tgn/data/audit.py
- Create: scripts/audit_dataset.py
- Test: tests/data_quality/test_processed_dataset.py

**Interfaces:**
- Produces: audit_dataset(path) -> AuditReport
- Produces: artifacts/audits/lanl.json

- [ ] **Step 1: Test failures for leakage and malformed data**

Audit tests must fail on:

- decreasing timestamps;
- duplicate event IDs;
- overlapping split times;
- a published malicious event in train/validation;
- missing red-team keys;
- NaN or infinite feature values;
- output rows disappearing without a recorded rejection reason.

- [ ] **Step 2: Implement the audit report**

Report split counts, label counts, timestamp ranges, host counts, first-seen hosts, category vocabularies, rejected rows and file hashes.

- [ ] **Step 3: Run the gate**

    python scripts/audit_dataset.py --data data/processed/lanl
    python -m pytest tests/data_quality -m data -q

Expected: the command exits non-zero on any failed invariant.

- [ ] **Step 4: Commit**

    git add src/latmove_tgn/data/audit.py scripts/audit_dataset.py tests/data_quality
    git commit -m "test: add processed dataset validity gate"

---

### Task 9: Define One Interface for Every Model

**Files:**
- Create: src/latmove_tgn/models/base.py
- Create: src/latmove_tgn/models/registry.py
- Test: tests/unit/models/test_model_contract.py

**Interfaces:**
- Produces: EventScorer protocol
- Produces: create_model(name, config) -> EventScorer

- [ ] **Step 1: Define the score-before-observe contract**

    from typing import Protocol
    from torch import Tensor
    from latmove_tgn.contracts import EventBatch

    class EventScorer(Protocol):
        def reset_state(self) -> None: ...
        def score_before_observe(self, batch: EventBatch) -> Tensor: ...
        def observe(self, batch: EventBatch) -> None: ...

Static models implement observe as a no-op. Temporal models update their state only inside observe.

- [ ] **Step 2: Add a contract test**

Use a spy scorer to assert that the evaluation loop calls:

    score_before_observe(batch_at_t)
    observe(batch_at_t)

and never the opposite order.

- [ ] **Step 3: Run tests and commit**

    python -m pytest tests/unit/models/test_model_contract.py -q
    git add src/latmove_tgn/models tests/unit/models
    git commit -m "feat: standardize event scorer interface"

---

### Task 10: Implement Simple Baselines and Correct Event Metrics

**Files:**
- Create: src/latmove_tgn/models/rarity.py
- Create: src/latmove_tgn/models/feature_models.py
- Create: src/latmove_tgn/evaluation/thresholds.py
- Create: src/latmove_tgn/evaluation/event_metrics.py
- Test: tests/unit/models/test_rarity.py
- Test: tests/unit/evaluation/test_thresholds.py
- Test: tests/unit/evaluation/test_event_metrics.py

**Interfaces:**
- Produces: PairRarityScorer
- Produces: IsolationForestScorer
- Produces: select_threshold_for_alert_budget(validation_scores, budget)
- Produces: compute_event_metrics(labels, scores, threshold)

- [ ] **Step 1: Hand-check event metrics**

For labels [1, 0, 1, 0], scores [0.9, 0.8, 0.2, 0.1], and threshold 0.5, assert:

- TP = 1, FP = 1, FN = 1, TN = 1;
- precision = recall = F1 = 0.5;
- average precision = 5 / 6;
- false alerts per million test events = 250000.

- [ ] **Step 2: Implement pair rarity**

PairRarityScorer counts observed training pairs. Its score for a later edge is:

    score = 1.0 / (1.0 + previous_pair_count)

It scores before incrementing the pair count.

- [ ] **Step 3: Implement feature-only anomaly baseline**

Fit IsolationForest on training feature vectors only. Select its alert threshold using validation scores at configured alert budgets of 10, 100 and 1000 alerts per million events. Test scores and labels must not enter threshold selection.

XGBoost belongs to the later labelled-scenario experiment because LANL's training period does not contain multiple labelled attack families.

- [ ] **Step 4: Run tests and commit**

    python -m pytest tests/unit/models/test_rarity.py tests/unit/evaluation -q
    git add src/latmove_tgn/models src/latmove_tgn/evaluation tests/unit
    git commit -m "feat: add anomaly baselines and event metrics"

---

### Task 11: Add Reproducible Negative Sampling, GRU and GraphSAGE

**Files:**
- Create: src/latmove_tgn/training/negative_sampling.py
- Create: src/latmove_tgn/models/gru.py
- Create: src/latmove_tgn/models/graphsage.py
- Test: tests/unit/training/test_negative_sampling.py
- Test: tests/unit/models/test_gru.py
- Test: tests/unit/models/test_graphsage.py

**Interfaces:**
- Produces: sample_negative_destinations(source, true_destination, seen_nodes, generator)
- Produces: GRULinkScorer
- Produces: GraphSAGELinkScorer

- [ ] **Step 1: Test negative sampling**

Tests must prove:

- the sampled destination differs from the true destination;
- future-only nodes cannot be sampled;
- self-loops are excluded when configured;
- a fixed seed produces identical negatives;
- sampler state updates after, not before, the current event.

- [ ] **Step 2: Implement GRU as time-without-graph baseline**

Maintain a hidden state per source host from its past event messages. Decode the likelihood of the real destination versus sampled destinations. At test time:

    anomaly_score = 1.0 - predicted_normal_link_probability

- [ ] **Step 3: Implement static GraphSAGE baseline**

Build the training graph from training edges only. Train a link decoder with observed edges and sampled non-edges. Do not provide event order or TGN memory to this model.

- [ ] **Step 4: Add shape and tiny-overfit tests**

On the fixture, each model must return one finite score per event, scores must not use labels, and a saved checkpoint must reproduce the next score.

- [ ] **Step 5: Commit**

    git add src/latmove_tgn/training src/latmove_tgn/models tests/unit
    git commit -m "feat: add temporal and static graph baselines"

---

### Task 12: Implement TGN with Explicit Memory Ordering

**Files:**
- Create: src/latmove_tgn/features/message_encoder.py
- Create: src/latmove_tgn/models/tgn.py
- Create: src/latmove_tgn/training/trainer.py
- Create: src/latmove_tgn/training/checkpoint.py
- Create: configs/models/tgn.yaml
- Test: tests/unit/models/test_tgn_memory.py
- Test: tests/integration/test_checkpoint_replay.py

**Interfaces:**
- Produces: TGNScorer.score_before_observe(batch) -> Tensor
- Produces: TGNScorer.observe(batch) -> None
- Produces: save_checkpoint and load_checkpoint

- [ ] **Step 1: Test the critical memory rule**

Use a memory spy. During scoring of event e2, assert that memory contains only events before e2. After scoring, observe must add e2 exactly once.

Add tests that:

- appending future events cannot change existing prefix scores;
- same-timestamp events share the same pre-timestamp memory;
- an out-of-order batch raises ValueError;
- changing test labels does not change scores;
- model weights stay frozen during online test replay;
- reset_state removes state from the previous seed;
- checkpoint reload reproduces the same next-event score.

- [ ] **Step 2: Implement the four TGN pieces**

1. Message encoder combines authentication category embeddings and nine causal features.
2. PyG TGNMemory stores recent host history.
3. Temporal graph embedding combines source/destination memory, time encoding and sampled recent neighbours.
4. Link predictor produces the probability that an observed edge resembles normal training activity.

The public method order is fixed:

    scores = model.score_before_observe(batch)
    model.observe(batch)

- [ ] **Step 3: Train self-supervised normal-link prediction**

For each true training edge, sample negative destinations already visible at that time. Optimize binary cross entropy between true-link logits and negative-link logits. Do not use LANL red-team labels in training.

- [ ] **Step 4: Overfit the tiny fixture**

    python scripts/train_model.py --config configs/dev.yaml --model tgn --max-steps 100

Expected: training loss decreases, all scores are finite, and reloading the checkpoint reproduces scores.

- [ ] **Step 5: Run memory and replay tests**

    python -m pytest tests/unit/models/test_tgn_memory.py -q
    python -m pytest tests/integration/test_checkpoint_replay.py -q

- [ ] **Step 6: Commit**

    git add src/latmove_tgn/features src/latmove_tgn/models src/latmove_tgn/training configs/models tests
    git commit -m "feat: add causal TGN link anomaly detector"

---

### Task 13: Build Time-Consistent Suspicious Paths

**Files:**
- Create: src/latmove_tgn/paths/builder.py
- Create: src/latmove_tgn/paths/scoring.py
- Create: src/latmove_tgn/paths/explanations.py
- Test: tests/unit/paths/test_path_builder.py

**Interfaces:**
- Consumes: list[AlertEdge]
- Produces: build_paths(alerts, config) -> list[SuspiciousPath]
- Produces: geometric_path_score(scores) -> float

- [ ] **Step 1: Write path rules as executable tests**

Tests must prove:

- A->B, B->C, C->D becomes one ordered path;
- A->B and X->Y never join;
- A->B cannot be followed by C->B;
- timestamps must strictly increase;
- a gap equal to the limit is allowed and a greater gap is rejected;
- cycles such as A->B->A are rejected;
- only 2-5 hop paths are returned;
- identical paths are deduplicated;
- a maximal path is not duplicated as all of its prefixes.

- [ ] **Step 2: Implement bounded temporal beam search**

Sort alerts by timestamp. Extend a path only when the next source equals the last destination, time increases, time gap is within max_gap_seconds, the node is not repeated, and max_hops is not exceeded. Retain the best beam_width candidates by score.

- [ ] **Step 3: Implement a transparent score**

For edge scores s1...sn:

    geometric_mean = exp(mean(log(max(si, 1e-12))))

Compare max, arithmetic mean and geometric mean during experiments. Do not add a learned path head until these baselines are measured.

- [ ] **Step 4: Implement evidence summaries**

Reasons may mention only features actually calculated, such as new host pair, short inter-hop gap, high recent fan-out, unusual destination or elevated failure rate. Do not call attention weights explanations.

- [ ] **Step 5: Run tests and commit**

    python -m pytest tests/unit/paths/test_path_builder.py -q
    git add src/latmove_tgn/paths tests/unit/paths
    git commit -m "feat: reconstruct time-consistent suspicious paths"

---

### Task 14: Add Path Metrics and Scenario-Labelled Evaluation

**Files:**
- Create: src/latmove_tgn/datasets/base.py
- Create: src/latmove_tgn/datasets/scenario_adapter.py
- Modify: src/latmove_tgn/models/feature_models.py
- Create: src/latmove_tgn/evaluation/path_metrics.py
- Test: tests/unit/datasets/test_scenario_adapter.py
- Test: tests/unit/evaluation/test_path_metrics.py

**Interfaces:**
- Produces: DatasetAdapter.preprocess(config) -> DatasetManifest
- Produces: DatasetAdapter.ground_truth_paths() -> list[GroundTruthPath]
- Produces: leave_one_technique_out(events, technique)
- Produces: compute_path_metrics(predicted, truth)
- Produces: XGBoostScenarioScorer trained only on known techniques

- [ ] **Step 1: Define the scenario CSV contract**

Each scenario-labelled event must include:

    event_id
    scenario_id
    technique
    timestamp
    source_host
    destination_host
    is_malicious
    path_id
    path_order

- [ ] **Step 2: Test true leave-one-technique-out splitting**

For held-out technique WinRM, assert that:

- no WinRM scenario appears in training or validation;
- all WinRM scenario events appear only in test;
- events from the same scenario never cross splits;
- validation thresholds are selected without WinRM scores or labels.

- [ ] **Step 3: Implement hand-checkable path metrics**

For true event IDs {e1, e2, e3} and predicted {e1, e2, e4}, assert edge precision and recall both equal 2/3 and exact-path detection is false.

Report:

- scenario detection rate;
- edge coverage of the true path;
- predicted-path precision;
- exact complete-path detection;
- time from scenario start to first alert.

LANL reports path ground truth as unavailable rather than zero.

- [ ] **Step 4: Add the labelled feature baseline**

Fit XGBoostScenarioScorer using benign events and known attack techniques from the scenario-labelled training split. Its feature columns and threshold must be identical across held-out-technique folds. The held-out technique is never used for fitting, validation or threshold selection.

- [ ] **Step 5: Commit**

    git add src/latmove_tgn/datasets src/latmove_tgn/models/feature_models.py src/latmove_tgn/evaluation/path_metrics.py tests/unit
    git commit -m "feat: add unseen-technique and path evaluation"

---

### Task 15: Standardize Experiments, Ablations and Reports

**Files:**
- Create: src/latmove_tgn/evaluation/evaluator.py
- Create: src/latmove_tgn/evaluation/reports.py
- Create: scripts/train_model.py
- Create: scripts/evaluate_run.py
- Create: configs/models/rarity.yaml
- Create: configs/models/isolation_forest.yaml
- Create: configs/models/xgboost.yaml
- Create: configs/models/gru.yaml
- Create: configs/models/graphsage.yaml
- Test: tests/integration/test_training_evaluation_protocol.py
- Test: tests/integration/test_synthetic_pipeline.py

**Interfaces:**
- Produces: run_experiment(config) -> RunManifest
- Produces: one standard artifact directory per run

- [ ] **Step 1: Enforce the experiment order**

The integration test spies on inputs and proves:

1. feature/vocabulary fitting receives training IDs only;
2. model fitting receives training IDs only;
3. threshold selection receives validation IDs only;
4. test replay is chronological;
5. test labels are passed only to metric functions;
6. learned weights do not change during test replay.

- [ ] **Step 2: Save complete run artifacts**

Each run creates:

    artifacts/runs/{run_id}/
    |-- config.yaml
    |-- manifest.json
    |-- environment.json
    |-- checkpoint/
    |-- scores.parquet
    |-- alerts.parquet
    |-- paths.json
    |-- event_metrics.json
    +-- path_metrics.json

The manifest records model name, dataset hash, split times, feature version, threshold, alert budget, seed, Git commit and dependency versions.

- [ ] **Step 3: Add TGN ablation configurations**

Run the same TGN with:

- time encoding disabled;
- memory disabled;
- edge/message features disabled;
- path aggregation disabled.

Changing an ablation flag must not change the data split or test events.

- [ ] **Step 4: Run the fixture matrix**

    python scripts/train_model.py --config configs/dev.yaml --model rarity
    python scripts/train_model.py --config configs/dev.yaml --model tgn --seed 42
    python scripts/evaluate_run.py --run-id fixture-run-id
    python -m pytest tests/integration -q

- [ ] **Step 5: Commit**

    git add configs src/latmove_tgn/evaluation scripts tests/integration
    git commit -m "feat: add reproducible experiment runner"

---

### Task 16: Expose Saved Results Through FastAPI

**Files:**
- Create: src/latmove_tgn/api/app.py
- Create: src/latmove_tgn/api/schemas.py
- Create: src/latmove_tgn/api/repository.py
- Create: src/latmove_tgn/api/routes.py
- Create: contracts/examples/attack-path.json
- Test: tests/integration/test_api_contract.py

**Interfaces:**
- Produces: GET /health
- Produces: GET /api/v1/runs
- Produces: GET /api/v1/runs/{run_id}/summary
- Produces: GET /api/v1/runs/{run_id}/events
- Produces: GET /api/v1/runs/{run_id}/paths

- [ ] **Step 1: Test the response contract**

Each alert includes event_id, timestamp, source, destination, anomaly_score, threshold, is_alert, model_version and run_id.

Assert:

- anomaly_score is in [0, 1] when presented as a probability-like score;
- is_alert equals anomaly_score >= threshold;
- timestamps are ISO-8601 UTC strings ending in Z;
- replay windows use [from, to);
- path hops are chronological and directionally connected;
- an empty window returns an empty list, not an error.

- [ ] **Step 2: Implement a read-only artifact repository**

Use DuckDB/Polars to read saved scores and paths. The API must never import the trainer or mutate a run.

- [ ] **Step 3: Run API tests**

    python -m pytest tests/integration/test_api_contract.py -q
    uvicorn latmove_tgn.api.app:app --reload

- [ ] **Step 4: Commit**

    git add src/latmove_tgn/api contracts tests/integration/test_api_contract.py
    git commit -m "feat: serve saved detection runs through API"

---

### Task 17: Build the Replay Dashboard

**Files:**
- Create: dashboard/app/page.tsx
- Create: dashboard/app/runs/[runId]/page.tsx
- Create: dashboard/components/RunSelector.tsx
- Create: dashboard/components/MetricCards.tsx
- Create: dashboard/components/AlertTable.tsx
- Create: dashboard/components/EventTimeline.tsx
- Create: dashboard/components/NetworkGraph.tsx
- Create: dashboard/components/ReplayControls.tsx
- Create: dashboard/lib/api.ts
- Create: dashboard/lib/types.ts
- Test: dashboard/lib/__tests__/contract.test.ts
- Test: dashboard/e2e/replay.spec.ts

**Interfaces:**
- Consumes: FastAPI JSON contracts from Task 16
- Produces: interactive saved-run replay

- [ ] **Step 1: Validate API responses with Zod**

Reject malformed timestamps, scores outside [0, 1], disconnected path hops and missing model/run identifiers.

- [ ] **Step 2: Build in this order**

1. Run selector.
2. Metric cards.
3. Alert table.
4. Timeline and time filter.
5. Cytoscape network graph.
6. Suspicious path highlighting.
7. Play, pause and reset replay controls.

- [ ] **Step 3: Test user-visible behaviour**

Tests prove:

- selecting an alert highlights its exact ordered event IDs;
- score 0.9 displays as 90%, not 0.9%;
- seconds are not treated as milliseconds;
- empty runs show a clear empty state;
- selected filters use the API's [from, to) rule;
- model version and chosen threshold are visible.

- [ ] **Step 4: Run frontend checks**

    cd dashboard
    npm run test -- --run
    npm run test:e2e

- [ ] **Step 5: Commit**

    git add dashboard
    git commit -m "feat: add lateral movement replay dashboard"

---

### Task 18: Final Research Verification and Documentation

**Files:**
- Modify: README.md
- Create: docs/dataset-protocol.md
- Create: docs/experiment-protocol.md
- Create: docs/result-table-template.md
- Create: .github/workflows/test.yml

**Interfaces:**
- Produces: repeatable commands and paper-ready result tables

- [ ] **Step 1: Run all blocking research tests**

    python -m pytest tests/unit -q
    python -m pytest tests/integration -q
    python -m pytest tests/data_quality -m data -q
    ruff check src tests

Do not trust results unless the following specifically pass:

- future events cannot change past features;
- label join cannot duplicate events;
- events are scored before memory update;
- same-time events are scored atomically;
- test labels cannot change scores or thresholds;
- hand-calculated event/path metrics match;
- path direction and time rules match;
- checkpoint replay is deterministic.

- [ ] **Step 2: Execute the final experiment matrix**

For each model and ablation:

- run seeds 42, 43 and 44;
- evaluate at 10, 100 and 1000 alerts per million;
- save per-seed metrics;
- calculate mean, standard deviation and bootstrap confidence intervals;
- record training/inference time and peak memory.

- [ ] **Step 3: Produce paper tables**

Create:

1. dataset and split statistics;
2. event detection results on LANL;
3. unseen-technique results on scenario-labelled data;
4. path reconstruction results;
5. TGN ablation results;
6. runtime and memory comparison.

- [ ] **Step 4: Document honest limitations**

State that LANL contains sparse event-level red-team labels from one simulated intrusion, full path ground truth is unavailable, the dashboard is offline replay, and the system ranks suspicious behaviour rather than guaranteeing zero-day detection.

- [ ] **Step 5: Commit**

    git add README.md docs .github
    git commit -m "docs: finalize reproducible research protocol"

---

## Milestone Gates

### Gate A: Data correctness

Do not start model training until Tasks 1-8 pass on the tiny fixture and processed-data audit.

### Gate B: Model correctness

Do not run full LANL experiments until Tasks 9-12 pass memory ordering, negative sampling and checkpoint replay tests.

### Gate C: Research validity

Do not create paper tables until Tasks 13-15 pass hand-calculated event/path metrics and threshold-selection tests.

### Gate D: Demo readiness

Do not present the dashboard until one saved fixture run travels from preprocessing to API to replay without changed event IDs, timestamps or scores.

## Recommended Team Parallelism

After Tasks 1-8 establish the contracts:

- Data owner: preprocessing, audits and scenario adapter.
- Model owner: baselines, TGN, checkpointing and ablations.
- Evaluation owner: thresholds, path builder, metrics and reports.
- Application owner: FastAPI, contracts, dashboard and replay tests.

All members share responsibility for the leakage tests and paper experiment protocol.

## Explicitly Deferred Features

- TGAT comparison;
- flow/DNS/process fusion;
- heterogeneous user-host-process graph;
- learned path-level neural head;
- Kafka or streaming infrastructure;
- Neo4j/PostgreSQL storage;
- live packet capture;
- automated attack execution;
- enterprise deployment.

Only add one deferred feature after the core experiment matrix and dashboard are complete.

## Execution Handoff

Plan implementation should proceed task by task with a review after every task. The recommended mode is subagent-driven development because data, models, evaluation and dashboard become independently reviewable after the shared contracts are stable.
