import importlib
import json
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = Path("docs/phase2/evidence/kaggle-task1-20261124/audited-inventory.json")
SEED_43_AUDIT = (
    Path("docs/phase2/evidence/kaggle-task1-20261124/core-s43-slice03")
    / "evidence/result-audit.json"
)


def loader():
    try:
        return importlib.import_module("scripts.lab_flow_evidence").load_flow_evidence
    except ModuleNotFoundError as exc:
        if exc.name == "scripts.lab_flow_evidence":
            pytest.fail("The focused-flow evidence loader is not implemented yet")
        raise


@pytest.fixture
def snapshot(tmp_path):
    inventory = json.loads((ROOT / INVENTORY).read_text(encoding="utf-8"))
    paths = [INVENTORY, *(Path(item["path"]) for item in inventory["sources"].values())]
    for path in paths:
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, target)
    return tmp_path


def test_reports_every_verified_run_with_seed_level_metrics(snapshot):
    evidence = loader()(snapshot)
    rows = {row["id"]: row for row in evidence["rows"]}
    assert len(evidence["rows"]) == len(rows) == 19
    assert {seed: sum(row["seed"] == seed for row in rows.values()) for seed in (42, 43, 44)} == {
        42: 11,
        43: 7,
        44: 1,
    }
    assert rows["star_tgn_hybrid-s43"] == {
        "id": "star_tgn_hybrid-s43",
        "label": "Learned hybrid",
        "average_precision": pytest.approx(0.0008615521539933282),
        "f1": pytest.approx(0.00032570613011969616),
        "precision": pytest.approx(0.0001635189273158368),
        "recall": 0.04,
        "seed": 43,
    }
    assert rows["tgn_gru_mean-s42"]["f1"] == pytest.approx(0.08433734939759036)
    assert rows["star_tgn_hybrid_no_path-s43"]["average_precision"] == pytest.approx(
        0.0009621795273559531
    )
    assert rows["tgn_attn-s44"]["recall"] == 0.0
    assert "supervised" in rows["xgboost_supervised-s42"]["label"].lower()
    assert not any("graphsage" in run_id or run_id.endswith("-s46") for run_id in rows)
    assert evidence["sample_sizes"] == {
        "validation_events": 100_052,
        "validation_labeled_positives": 52,
        "test_events": 250_050,
        "test_labeled_positives": 50,
        "test_negative_labeled_events": 250_000,
    }
    assert evidence["coverage"] == {
        "verified_focused": 19,
        "registered_focused": 55,
        "verified_core": 15,
        "registered_core": 35,
    }
    assert evidence["validation_alert_target_per_million"] == 1_000
    assert INVENTORY.as_posix() in evidence["sources"]
    assert SEED_43_AUDIT.as_posix() in evidence["sources"]
    assert any("not independent" in caveat.lower() for caveat in evidence["caveats"])
    json.dumps(evidence, allow_nan=False)


def test_missing_source_fails_closed_instead_of_serving_partial_runs(snapshot):
    (snapshot / SEED_43_AUDIT).unlink()
    with pytest.raises(ValueError, match="evidence unavailable"):
        loader()(snapshot)


def test_modified_audit_fails_closed_even_if_json_is_well_formed(snapshot):
    audit_file = snapshot / SEED_43_AUDIT
    audit = json.loads(audit_file.read_text(encoding="utf-8"))
    audit["verified_runs"][0]["average_precision"] = 0.99
    audit_file.write_text(json.dumps(audit), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity"):
        loader()(snapshot)


def test_rewritten_inventory_cannot_hide_a_low_scoring_run(snapshot):
    inventory_file = snapshot / INVENTORY
    inventory = json.loads(inventory_file.read_text(encoding="utf-8"))
    inventory["runs"] = [row for row in inventory["runs"] if row["run_id"] != "tgn_attn-s43"]
    inventory["verified_focused"] -= 1
    inventory["verified_core"] -= 1
    inventory["counts_by_model"]["tgn_attn"] -= 1
    inventory_file.write_text(json.dumps(inventory), encoding="utf-8")
    with pytest.raises(ValueError, match="integrity"):
        loader()(snapshot)
