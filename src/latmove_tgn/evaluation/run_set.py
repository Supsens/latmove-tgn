"""Create and validate the exact set of runs used for a results build."""

import hashlib
import json
import os
import tempfile
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Protocol

import yaml

from latmove_tgn.config import AppConfig
from latmove_tgn.contracts import RunManifest
from latmove_tgn.evaluation.run_repository import validate_run

RUN_SET_SCHEMA_VERSION = 1


class RunSetRecord(Protocol):
    """The immutable-run fields required to validate an active run set."""

    @property
    def run_dir(self) -> Path: ...

    @property
    def run_id(self) -> str: ...

    @property
    def dataset_name(self) -> str: ...

    @property
    def dataset_hash(self) -> str: ...

    @property
    def model_name(self) -> str: ...

    @property
    def seed(self) -> int: ...

    @property
    def alert_budget_per_million(self) -> int: ...


def config_fingerprint(config: AppConfig) -> str:
    """Return the SHA-256 of canonical, fully validated configuration JSON."""

    canonical_json = json.dumps(
        config.model_dump(mode="json"),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def _dataset_hash(config: AppConfig) -> str:
    manifest_path = config.dataset.processed_dir / "subset_manifest.json"
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"processed dataset manifest is missing: {manifest_path}") from error
    if not isinstance(raw, dict):
        raise ValueError(f"processed dataset manifest has no dataset_hash: {manifest_path}")
    dataset_hash = raw.get("dataset_hash")
    if not isinstance(dataset_hash, str):
        raise ValueError(f"processed dataset manifest has no dataset_hash: {manifest_path}")
    return dataset_hash


def _expected_models(config: AppConfig) -> tuple[str, ...]:
    models = (*config.experiment.models, *config.experiment.ablations)
    if len(set(models)) != len(models):
        raise ValueError("experiment models and ablations must not overlap")
    return models


def _expected_combinations(
    config: AppConfig,
) -> set[tuple[str, int, int]]:
    return {
        (model, seed, budget)
        for model in _expected_models(config)
        for seed in config.experiment.seeds
        for budget in config.experiment.alert_budgets_per_million
    }


def _assert_complete_matrix(
    config: AppConfig,
    dataset_hash: str,
    records: Iterable[RunSetRecord],
) -> None:
    expected = _expected_combinations(config)
    observed: dict[tuple[str, int, int], RunSetRecord] = {}
    run_ids: set[str] = set()
    for record in records:
        if record.run_id in run_ids:
            raise ValueError(f"duplicate run ID in active run set: {record.run_id}")
        run_ids.add(record.run_id)
        if record.dataset_name != config.dataset.name:
            raise ValueError(
                "active run-set dataset name does not match configuration: "
                f"{record.run_id}"
            )
        if record.dataset_hash != dataset_hash:
            raise ValueError(
                "active run-set dataset hash does not match configuration: "
                f"{record.run_id}"
            )
        combination = (
            record.model_name,
            record.seed,
            record.alert_budget_per_million,
        )
        if combination in observed:
            raise ValueError(
                "duplicate model/seed/budget tuple in active run set: "
                f"{combination}"
            )
        observed[combination] = record
    observed_combinations = set(observed)
    if observed_combinations != expected:
        missing = sorted(expected - observed_combinations)
        unexpected = sorted(observed_combinations - expected)
        raise ValueError(
            "active run set has an incomplete or heterogeneous matrix: "
            f"missing={missing}, unexpected={unexpected}"
        )


def _atomic_write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        temporary_path.replace(path)
    except Exception:
        if temporary_path.exists():
            temporary_path.unlink()
        raise


def _validate_selected_run_artifacts(
    config: AppConfig,
    runs: Sequence[RunManifest],
    run_root: Path,
) -> None:
    resolved_root = run_root.resolve()
    expected_fingerprint = config_fingerprint(config)
    for run in runs:
        resolved_run_dir = run.run_dir.resolve()
        if resolved_run_dir.parent != resolved_root:
            raise ValueError(
                "selected run directory is not a direct child of the active "
                f"run root: {run.run_dir}"
            )
        if resolved_run_dir.name != run.run_id:
            raise ValueError(
                "selected run directory does not match its run ID: "
                f"{run.run_id}"
            )
        try:
            raw_config = yaml.safe_load(
                (resolved_run_dir / "config.yaml").read_text(encoding="utf-8")
            )
            run_config = AppConfig.model_validate(raw_config)
        except (OSError, ValueError, yaml.YAMLError) as error:
            raise ValueError(
                f"cannot validate configuration for selected run {run.run_id}"
            ) from error
        if config_fingerprint(run_config) != expected_fingerprint:
            raise ValueError(
                "selected run configuration fingerprint does not match active "
                f"configuration: {run.run_id}"
            )
        validation = validate_run(resolved_run_dir)
        if not validation.passed:
            raise ValueError(
                f"selected run is not a valid immutable artifact: {run.run_id}: "
                f"{validation.errors}"
            )


def write_active_run_set(
    config: AppConfig,
    runs: Sequence[RunManifest],
    path: Path,
    run_root: Path | None = None,
) -> dict[str, object]:
    """Atomically publish the complete matrix that is active for ``config``."""

    expected_run_root = (run_root or path.parent).resolve()
    if path.parent.resolve() != expected_run_root:
        raise ValueError("active run-set manifest must be located in its run root")
    dataset_hash = _dataset_hash(config)
    _validate_selected_run_artifacts(config, runs, expected_run_root)
    _assert_complete_matrix(config, dataset_hash, runs)
    run_ids = sorted(run.run_id for run in runs)
    payload: dict[str, object] = {
        "schema_version": RUN_SET_SCHEMA_VERSION,
        "config_fingerprint": config_fingerprint(config),
        "dataset_name": config.dataset.name,
        "dataset_hash": dataset_hash,
        "expected_models": list(_expected_models(config)),
        "expected_seeds": list(config.experiment.seeds),
        "expected_alert_budgets_per_million": list(
            config.experiment.alert_budgets_per_million
        ),
        "expected_run_ids": run_ids,
    }
    _atomic_write_json(path, payload)
    return payload


def _string_list(payload: dict[str, object], key: str) -> list[str]:
    value = payload.get(key)
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"active run-set {key} must be a list of strings")
    return value


def _integer_list(payload: dict[str, object], key: str) -> list[int]:
    value = payload.get(key)
    if not isinstance(value, list) or any(
        not isinstance(item, int) or isinstance(item, bool) for item in value
    ):
        raise ValueError(f"active run-set {key} must be a list of integers")
    return value


def _validate_payload(config: AppConfig, payload: dict[str, object]) -> None:
    expected_keys = {
        "schema_version",
        "config_fingerprint",
        "dataset_name",
        "dataset_hash",
        "expected_models",
        "expected_seeds",
        "expected_alert_budgets_per_million",
        "expected_run_ids",
    }
    if set(payload) != expected_keys:
        raise ValueError("active run-set manifest has an unsupported schema")
    if payload["schema_version"] != RUN_SET_SCHEMA_VERSION:
        raise ValueError("active run-set manifest schema version is unsupported")
    if payload["config_fingerprint"] != config_fingerprint(config):
        raise ValueError("active run-set configuration fingerprint does not match --config")
    if payload["dataset_name"] != config.dataset.name:
        raise ValueError("active run-set dataset name does not match --config")
    if payload["dataset_hash"] != _dataset_hash(config):
        raise ValueError("active run-set dataset hash does not match --config")
    if _string_list(payload, "expected_models") != list(_expected_models(config)):
        raise ValueError("active run-set expected models do not match --config")
    if _integer_list(payload, "expected_seeds") != list(config.experiment.seeds):
        raise ValueError("active run-set expected seeds do not match --config")
    if _integer_list(
        payload, "expected_alert_budgets_per_million"
    ) != list(config.experiment.alert_budgets_per_million):
        raise ValueError("active run-set expected alert budgets do not match --config")
    run_ids = _string_list(payload, "expected_run_ids")
    if not run_ids:
        raise ValueError("active run-set has no expected run IDs")
    if len(set(run_ids)) != len(run_ids):
        raise ValueError("active run-set contains duplicate expected run IDs")
    expected_count = len(_expected_combinations(config))
    if len(run_ids) != expected_count:
        raise ValueError(
            "active run-set has an incomplete matrix: "
            f"expected {expected_count} run IDs, found {len(run_ids)}"
        )


def load_active_run_set(config: AppConfig, path: Path) -> dict[str, object]:
    """Load and validate an active run-set manifest against ``config``."""

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ValueError(f"active run-set manifest is missing: {path}") from error
    if not isinstance(raw, dict):
        raise ValueError("active run-set manifest must be a JSON object")
    payload = {str(key): value for key, value in raw.items()}
    _validate_payload(config, payload)
    return payload


def validate_active_run_set_records(
    config: AppConfig,
    payload: dict[str, object],
    records: Iterable[RunSetRecord],
) -> None:
    """Verify that selected immutable runs exactly realize the active matrix."""

    _validate_payload(config, payload)
    record_list = list(records)
    expected_run_ids = _string_list(payload, "expected_run_ids")
    actual_run_ids = [record.run_id for record in record_list]
    if set(actual_run_ids) != set(expected_run_ids):
        missing = sorted(set(expected_run_ids) - set(actual_run_ids))
        unexpected = sorted(set(actual_run_ids) - set(expected_run_ids))
        raise ValueError(
            "active run-set IDs do not match selected artifacts: "
            f"missing={missing}, unexpected={unexpected}"
        )
    for record in record_list:
        try:
            raw_config = yaml.safe_load(
                (record.run_dir / "config.yaml").read_text(encoding="utf-8")
            )
            run_config = AppConfig.model_validate(raw_config)
        except (OSError, ValueError, yaml.YAMLError) as error:
            raise ValueError(
                f"cannot validate configuration for run {record.run_id}"
            ) from error
        if config_fingerprint(run_config) != payload["config_fingerprint"]:
            raise ValueError(
                "run configuration fingerprint does not match active run set: "
                f"{record.run_id}"
            )
    _assert_complete_matrix(config, _dataset_hash(config), record_list)
