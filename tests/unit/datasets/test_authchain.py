from pathlib import Path

from latmove_tgn.datasets.authchain import (
    UNSEEN_TECHNIQUES,
    AuthChainSpec,
    generate_authchain,
    render_digest,
    verify_authchain,
    write_authchain,
)
from latmove_tgn.datasets.scenario_adapter import (
    ScenarioAdapter,
    temporal_leave_one_technique_out,
)

SMALL = AuthChainSpec(scenarios_per_technique=4, benign_events=60)


def _written(tmp_path: Path) -> Path:
    path = tmp_path / "authchain.csv"
    write_authchain(generate_authchain(SMALL), path)
    return path


def test_generator_is_deterministic_and_seed_sensitive() -> None:
    assert render_digest(generate_authchain(SMALL)) == render_digest(
        generate_authchain(SMALL)
    )
    other = AuthChainSpec(scenarios_per_technique=4, benign_events=60, seed=7)
    assert render_digest(generate_authchain(SMALL)) != render_digest(
        generate_authchain(other)
    )


def test_written_file_matches_spec_and_adapter_contract(tmp_path: Path) -> None:
    path = _written(tmp_path)
    assert verify_authchain(path, SMALL)
    assert not verify_authchain(tmp_path / "missing.csv", SMALL)
    adapter = ScenarioAdapter(path)
    events = adapter.events()
    assert len(events) == len(generate_authchain(SMALL))
    expected_paths = (
        len(SMALL.known_techniques) + len(SMALL.unseen_techniques)
    ) * SMALL.scenarios_per_technique
    assert len(adapter.ground_truth_paths()) == expected_paths


def test_temporal_split_is_chronological_and_isolates_technique(
    tmp_path: Path,
) -> None:
    events = ScenarioAdapter(_written(tmp_path)).events()
    known = tuple(item.name for item in SMALL.known_techniques)
    unseen_names = {item.name for item in UNSEEN_TECHNIQUES}
    for technique in UNSEEN_TECHNIQUES:
        split = temporal_leave_one_technique_out(
            events,
            technique.name,
            train_end=SMALL.train_end,
            validation_end=SMALL.validation_end,
            known_techniques=known,
        )
        assert split.train and split.validation and split.test
        assert all(event.technique != technique.name for event in split.train)
        assert all(event.technique != technique.name for event in split.validation)
        assert all(
            event.timestamp >= SMALL.validation_end
            for event in split.test
            if event.technique == technique.name
        )
        present = {
            event.technique
            for event in split.train + split.validation + split.test
        }
        assert not (present & (unseen_names - {technique.name}))
        assert max(event.timestamp for event in split.train) < min(
            event.timestamp for event in split.validation
        )
        assert max(event.timestamp for event in split.validation) <= min(
            event.timestamp for event in split.test
        )
        assert all(
            event.is_malicious for event in split.train if event.technique != "benign"
        )
