"""Verify the actual reports that can be presented without rerunning training."""

import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from scripts import computer_lab

ROOT = Path(__file__).resolve().parents[2]


def test_rebuild_and_download_use_actual_distinct_studies(tmp_path: Path) -> None:
    from scripts.mentor_results import build_reports

    out = tmp_path / "absent" / "results_mentor"
    data, errors = build_reports(ROOT, out)
    assert not errors
    assert set(data) == {"benchmark", "corrected_control", "fusion", "flow", "xgb_fusion", "kev"}
    with (out / "kev_annotation_proxy.csv").open(encoding="utf-8") as stream:
        proxy = list(csv.DictReader(stream))
    assert len(proxy) == 3
    assert float(next(r["average_precision"] for r in proxy if r["id"] == "tuned_kev")) == (
        pytest.approx(.8755283624)
    )
    with (out / "matched_xgboost_tgn.csv").open(encoding="utf-8") as stream:
        xgb_rows = list(csv.DictReader(stream))
    assert len(xgb_rows) == 3
    assert any(float(r["average_precision"]) == pytest.approx(.63166777) for r in xgb_rows)
    assert all(int(r["true_alerts"]) + int(r["false_alerts"]) >= 0 for r in xgb_rows)
    with (out / "matched_tgn_fusion.csv").open(encoding="utf-8") as stream:
        fused = list(csv.DictReader(stream))
    assert len(fused) == 5 and all(float(r["hybrid_minus_tgn_ap"]) > 0 for r in fused)
    with (out / "historical_benchmark.csv").open(encoding="utf-8-sig") as stream:
        base = next(row for row in csv.DictReader(stream) if row["id"] == "tgn")
    assert float(base["average_precision"]) == pytest.approx(.1008790991)
    assert float(base["f1"]) == pytest.approx(.0788997974)
    with (out / "paired_validation.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 5 and float(rows[-1]["delta_ap"]) < 0
    with (out / "focused_flow.csv").open(encoding="utf-8-sig") as stream:
        assert len(list(csv.DictReader(stream))) == data["flow"]["coverage"]["verified_focused"]
    import xml.etree.ElementTree as ET

    assert ET.parse(out / "historical_average_precision.svg").getroot().tag.endswith("svg")
    assert "0.1009" in (out / "README.md").read_text(encoding="utf-8")


def test_missing_inputs_do_not_generate_or_serve_scores(tmp_path: Path) -> None:
    from scripts.mentor_results import build_reports

    out = tmp_path / "results_mentor"
    data, errors = build_reports(tmp_path, out)
    assert not data and set(errors) == {
        "benchmark", "corrected_control", "fusion", "flow", "xgb_fusion", "kev",
    }
    assert not list(out.glob("*.csv"))


def test_home_is_evidence_and_replay_stays_separate(tmp_path: Path) -> None:
    app = computer_lab.create_lab(
        ROOT / "artifacts/windows-trained-prototype/bundle", tmp_path / "lab.sqlite", 16,
        export_dir=tmp_path / "export", review_db=tmp_path / "review.sqlite",
    )
    with TestClient(app) as client:
        assert "Alert review" in client.get("/").text
        assert "Model comparison" in client.get("/results").text
        actual = client.get("/api/cases").json()
        assert actual["provenance"]["alert_count"] == len(actual["cases"]) == 7
        assert 'id="network"' in client.get("/replay").text
        response = client.get("/api/evidence/benchmark")
        assert response.status_code == 200
        assert len(response.json()["rows"]) == 8
        export = client.get("/exports/benchmark.csv")
        assert export.status_code == 200
        assert "attachment" in export.headers["content-disposition"]
        assert "0.100879" in export.text
        assert client.get("/exports/unknown.csv").status_code == 404
        fresh = client.get("/api/recalculate/paired-validation")
        assert fresh.status_code == 200
        computed = fresh.json()
        assert computed["verification_mode"] == "per_event"
        assert computed["seed_count"] == 5 and computed["unique_validation_events"] == 3064
        assert computed["recomputed_ap"] == pytest.approx(.2143356958)
        assert computed["calculation_ms"] > 0
