from pathlib import Path

import numpy as np

from latmove_tgn.datasets.authchain import (
    UNSEEN_TECHNIQUES,
    AuthChainSpec,
    generate_authchain,
    write_authchain,
)
from latmove_tgn.datasets.scenario_adapter import (
    ScenarioAdapter,
    temporal_leave_one_technique_out,
)
from latmove_tgn.datasets.scenario_pipeline import (
    prepare_scenario_data,
    scenario_event_ids,
)
from latmove_tgn.features.causal_features import FEATURE_NAMES

SMALL = AuthChainSpec(scenarios_per_technique=4, benign_events=60)


def _split(tmp_path: Path):
    path = tmp_path / "authchain.csv"
    write_authchain(generate_authchain(SMALL), path)
    events = ScenarioAdapter(path).events()
    split = temporal_leave_one_technique_out(
        events,
        UNSEEN_TECHNIQUES[0].name,
        train_end=SMALL.train_end,
        validation_end=SMALL.validation_end,
        known_techniques=tuple(item.name for item in SMALL.known_techniques),
    )
    return events, split


def test_prepare_scenario_data_builds_causal_batches(tmp_path: Path) -> None:
    events, split = _split(tmp_path)
    data = prepare_scenario_data(split, scenario_event_ids(events))
    assert data.train and data.validation and data.test
    for partition in (data.train, data.validation, data.test):
        timestamps = [batch.timestamp for batch in partition]
        assert timestamps == sorted(timestamps)
        for batch in partition:
            rows = batch.events.events
            assert batch.features.shape == (len(rows), len(FEATURE_NAMES))
            assert len({event.timestamp for event in rows}) == 1


def test_features_are_standardized_with_train_statistics(tmp_path: Path) -> None:
    events, split = _split(tmp_path)
    event_ids = scenario_event_ids(events)
    data = prepare_scenario_data(split, event_ids)
    train = np.vstack([batch.features for batch in data.train])
    assert np.allclose(train.mean(axis=0), 0.0, atol=1e-9)
    std = train.std(axis=0)
    assert np.all((np.abs(std - 1.0) < 1e-9) | (std < 1e-9))

    raw = prepare_scenario_data(split, event_ids, standardize_features=False)
    raw_train = np.vstack([batch.features for batch in raw.train])
    assert not np.allclose(raw_train.mean(axis=0), 0.0, atol=1e-6)


def test_ground_truth_paths_reference_test_events(tmp_path: Path) -> None:
    events, split = _split(tmp_path)
    event_ids = scenario_event_ids(events)
    data = prepare_scenario_data(split, event_ids)
    test_ids = {str(event_ids[event.event_id]) for event in split.test}
    assert data.test_truth
    for path in data.test_truth:
        assert path.event_ids
        assert set(path.event_ids) <= test_ids
        assert path.technique == UNSEEN_TECHNIQUES[0].name
