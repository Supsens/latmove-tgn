"""Causal feature batches and path truth for controlled scenarios.

Neural scorers in this repository receive raw causal counts (pair frequency,
fan-out, recency in seconds) whose magnitudes range from 0 to well over 100.
Unscaled inputs drive the ReLU edge encoders into a dead state, so this pipeline
standardises every feature with statistics estimated on the training partition
only and reuses those statistics for validation and test.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from latmove_tgn.contracts import AuthEvent, GroundTruthPath
from latmove_tgn.data.splits import group_atomic_batches
from latmove_tgn.datasets.scenario_adapter import ScenarioEvent, ScenarioSplit
from latmove_tgn.features.causal_features import CausalFeatureState, FeatureVocabulary
from latmove_tgn.features.scaling import feature_statistics, standardize
from latmove_tgn.models.base import ModelBatch

__all__ = [
    "ScenarioData",
    "feature_statistics",
    "ground_truth_paths",
    "prepare_scenario_data",
    "scenario_event_ids",
    "standardize",
]


@dataclass(frozen=True, slots=True)
class ScenarioData:
    train: tuple[ModelBatch, ...]
    validation: tuple[ModelBatch, ...]
    test: tuple[ModelBatch, ...]
    test_events: tuple[ScenarioEvent, ...]
    test_truth: tuple[GroundTruthPath, ...]
    feature_mean: tuple[float, ...]
    feature_std: tuple[float, ...]


def scenario_event_ids(events: tuple[ScenarioEvent, ...]) -> dict[str, int]:
    """Map string scenario event identifiers to stable integer identifiers."""

    return {event.event_id: index for index, event in enumerate(events)}


def _auth_event(event: ScenarioEvent, event_id: int) -> AuthEvent:
    return AuthEvent(
        event_id=event_id,
        timestamp=event.timestamp,
        source_user=event.source_user,
        source_host=event.source_host,
        destination_host=event.destination_host,
        authentication_type=event.authentication_type,
        logon_type=event.logon_type,
        success=event.success,
        label=int(event.is_malicious),
    )


def _partition_batches(
    events: tuple[ScenarioEvent, ...],
    event_ids: dict[str, int],
    state: CausalFeatureState,
) -> tuple[ModelBatch, ...]:
    auth_events = [_auth_event(event, event_ids[event.event_id]) for event in events]
    batches = []
    for batch in group_atomic_batches(auth_events):
        features = state.transform(batch)
        batches.append(ModelBatch(batch, features))
        state.observe(batch)
    return tuple(batches)


def ground_truth_paths(
    events: tuple[ScenarioEvent, ...],
    event_ids: dict[str, int],
) -> tuple[GroundTruthPath, ...]:
    """Rebuild ordered path truth using the shared integer event identifiers."""

    grouped: dict[str, list[ScenarioEvent]] = defaultdict(list)
    for event in events:
        if event.path_id is not None:
            grouped[event.path_id].append(event)
    paths = []
    for path_id, rows in sorted(grouped.items()):
        ordered = sorted(rows, key=lambda event: event.path_order or 0)
        paths.append(
            GroundTruthPath(
                path_id=path_id,
                scenario_id=ordered[0].scenario_id,
                technique=ordered[0].technique,
                event_ids=tuple(str(event_ids[event.event_id]) for event in ordered),
                start_time=ordered[0].timestamp,
            )
        )
    return tuple(paths)


def prepare_scenario_data(
    split: ScenarioSplit,
    event_ids: dict[str, int],
    vocabulary: FeatureVocabulary | None = None,
    standardize_features: bool = True,
) -> ScenarioData:
    """Compute causal features in replay order and attach test path truth."""

    resolved = vocabulary
    if resolved is None:
        resolved = FeatureVocabulary.fit(
            _auth_event(event, event_ids[event.event_id]) for event in split.train
        )
    state = CausalFeatureState(resolved)
    train = _partition_batches(split.train, event_ids, state)
    validation = _partition_batches(split.validation, event_ids, state)
    test = _partition_batches(split.test, event_ids, state)
    mean, std = feature_statistics(train)
    if standardize_features:
        train = standardize(train, mean, std)
        validation = standardize(validation, mean, std)
        test = standardize(test, mean, std)
    return ScenarioData(
        train=train,
        validation=validation,
        test=test,
        test_events=split.test,
        test_truth=ground_truth_paths(split.test, event_ids),
        feature_mean=tuple(float(value) for value in mean),
        feature_std=tuple(float(value) for value in std),
    )
