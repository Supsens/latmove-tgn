from pathlib import Path

from latmove_tgn.datasets.scenario_adapter import (
    ScenarioAdapter,
    leave_one_technique_out,
)

SCENARIOS = Path("data/scenarios/controlled_auth.csv")


def test_scenario_adapter_loads_documented_contract_and_paths() -> None:
    adapter = ScenarioAdapter(SCENARIOS)
    events = adapter.events()
    truth = adapter.ground_truth_paths()
    assert {"RDP", "SMB", "WinRM"} <= {event.technique for event in events}
    assert len(truth) == 3
    assert all(len(path.event_ids) == 3 for path in truth)
    assert all(path.start_time > 0 for path in truth)


def test_leave_one_technique_out_keeps_scenarios_isolated() -> None:
    events = ScenarioAdapter(SCENARIOS).events()
    split = leave_one_technique_out(events, "WinRM")
    assert not any(event.technique == "WinRM" for event in split.train)
    assert not any(event.technique == "WinRM" for event in split.validation)
    assert any(event.technique == "WinRM" for event in split.test)

    memberships: dict[str, set[str]] = {}
    for name, rows in (
        ("train", split.train),
        ("validation", split.validation),
        ("test", split.test),
    ):
        for event in rows:
            memberships.setdefault(event.scenario_id, set()).add(name)
    assert all(len(names) == 1 for names in memberships.values())
