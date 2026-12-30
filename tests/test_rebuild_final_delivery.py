"""End-to-end checks for the presentation-only offline release."""
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/rebuild_final_delivery.py"


def launch(out, script=SCRIPT):
    return subprocess.run(
        [sys.executable, "-B", str(script), "--out", str(out)],
        capture_output=True, encoding="utf-8", check=False,
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def tree(path):
    return {p.relative_to(path).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in path.rglob("*") if p.is_file()}


def test_deleting_a_publication_folder_does_not_change_its_rebuild(tmp_path):
    first = tmp_path / "disposable-results"
    result = launch(first)
    assert result.returncode == 0, result.stdout + result.stderr
    assets = tree(first)
    assert set(Path(k).suffix for k in assets) == {".md", ".csv", ".json", ".svg"}
    manifest = json.loads((first / "provenance.json").read_bytes())
    expected_figures = {
        "figures/lanl_full_ap.svg": ("lanl_flow/matched_full.csv", "test_AP", 50 / 250050),
        "figures/lanl_kev_panel_ap.svg":
            ("lanl_kev/test_panel.csv", "panel_average_precision", 50 / 1050),
        "figures/external_synthetic_full_ap.svg":
            ("external_synthetic/full_test.csv", "test_AP", .47),
        "figures/external_synthetic_panel_ap.svg":
            ("external_synthetic/kev_uniform_panel.csv", "sample_AP", 250 / 512),
        "figures/lanl_kev_queue_validation_ap.svg":
            ("lanl_kev/frozen_queue.csv", "within_queue_AP", 35 / 100),
        "figures/lanl_kev_queue_test_ap.svg":
            ("lanl_kev/frozen_queue.csv", "within_queue_AP", 37 / 152),
        "figures/fusion_lanl_ap.svg":
            ("logistic_tgn_fusion/comparison.csv", "test_AP", 50 / 250050),
        "figures/fusion_external_ap.svg":
            ("logistic_tgn_fusion/comparison.csv", "test_AP", .47),
    }
    rank_figure="figures/new_dataset_ranks.svg"
    assert set(expected_figures) | {rank_figure} == set(manifest["figures"])
    assert assets[rank_figure]==manifest["figures"][rank_figure]
    with (first/"new_datasets/ranking.csv").open(encoding="utf-8",newline="") as f:
        actual={(r["cohort"],r["arm"]):(r["rank"],r["average_precision"]) for r in csv.DictReader(f)}
    matrix=ET.parse(first/rank_figure).getroot().findall(".//*[@data-arm]")
    assert len(matrix)>=10
    for cell in matrix:
        assert actual[(cell.get("data-cohort"),cell.get("data-arm"))]==(cell.get("data-rank"),cell.get("data-ap"))
    for fig, (source, ap, prevalence) in expected_figures.items():
        assert assets[fig] == manifest["figures"][fig]
        svg = ET.parse(first / fig).getroot()
        assert svg.get("role") == "img"
        assert svg.find("{*}title").text and svg.find("{*}desc").text
        with (first / source).open(newline="") as f:
            table = list(csv.DictReader(f))
        if ap == "within_queue_AP":
            split = "validation" if "_validation_" in fig else "test"
            expected = {r["method"]: r[ap] for r in table if r["split"] == split}
            assert set(expected) == {"xgboost", "base_tgn", "kev_released", "kev_tuned"}
        elif source == "logistic_tgn_fusion/comparison.csv":
            study = "lanl" if "fusion_lanl" in fig else "external"
            expected = {r["arm"]: r[ap] for r in table if r["study"] == study}
            assert set(expected) == {"raw_lr", "raw_tgn", "raw_xgb", "meta_lr", "meta_lr_tgn",
                                     "meta_lr_xgb", "meta_lr_xgb_tgn"}
        else:
            expected = {r["model"]: r[ap] for r in table}
        if ap == "sample_AP":
            assert {(r["rows"], r["positives"]) for r in table} == {("512", "250")}
            assert len(table) == 20
            assert {"kev_released", "kev_frozen_lanl", "tgn_attn"} <= set(expected)
        assert abs(float(svg.attrib["data-prevalence"]) - prevalence) < 1e-12
        observed = {g.attrib["data-model"]: g.attrib["data-ap"]
                    for g in svg.findall(".//*[@data-model]")}
        assert observed == expected
        ticks = {t.text: float(t.attrib["x"]) for t in svg.findall(".//{*}text")
                 if t.text in {"0", "1"}}
        for mark in svg.findall(".//*[@data-model]"):
            dot = mark.find("{*}circle")
            displayed_ap = (float(dot.attrib["cx"]) - ticks["0"]) / (ticks["1"] - ticks["0"])
            assert abs(displayed_ap - float(expected[mark.attrib["data-model"]])) < 1e-7
    assert {p for p in assets if p.endswith(".csv")} == set(manifest["tables"])
    assert {name for name in manifest["tables"] if name.startswith("logistic_tgn_fusion/")} == {
        "logistic_tgn_fusion/" + name for name in
        ("comparison.csv", "contrasts.csv", "day_contrasts.csv", "coefficients.csv")}
    path_tables = {"family_comparison.csv": 16, "seed_cells.csv": 80, "paired_family.csv": 8}
    assert {n for n in manifest["tables"] if n.startswith("authchain_path/")} == {
        "authchain_path/" + n for n in path_tables}
    for name, count in path_tables.items():
        with (first / "authchain_path" / name).open(newline="", encoding="utf-8") as f:
            aggregates = list(csv.DictReader(f))
        assert len(aggregates) == count
        assert not {"event_id", "timestamp", "source", "destination", "host", "predicted_event_ids",
                    "true_event_ids", "event_ids"} & set(aggregates[0])
        if "predicted_paths" in aggregates[0]:
            assert all(int(r["predicted_paths"]) >= 0 for r in aggregates)
        if name == "family_comparison.csv":
            assert {(r["all_seed_path_replays"], r["direct_path_replays"]) for r in aggregates} == {
                ("150", "90")}
            assert {(r["fixture"], r["family"], r["arm"]) for r in aggregates} == {
                (v, f, a) for v in ("v1", "v2") for f in ("DCOM", "PassTheHash", "SSH", "WMI")
                for a in ("tgn", "gru")}
        if name == "seed_cells.csv":
            assert {r["true_paths"] for r in aggregates} == {"30"}
            assert sum(bool(r["entry_in_paths"]) for r in aggregates) == 48
            assert sum(bool(r["prefix2_at_start"]) for r in aggregates) == 48
    for name, entry in manifest["tables"].items():
        assert entry["sha256"] == assets[name]
    with (first / "external_synthetic/full_test.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert {"tgn_attn", "tgn_no_time", "tgn_no_memory", "tgn_no_edge_features"} <= {r["model"] for r in rows}
    assert len(rows) == 18
    assert {"kev_released", "kev_frozen_lanl"} == set(manifest["unavailable_external_full_test_primary_arms"])
    assert {(r["test_events"], r["test_positives"]) for r in rows} == {("90000", "42300")}
    with (first / "lanl_kev/test_panel.csv").open(newline="") as f:
        panel = list(csv.DictReader(f))
    assert len(panel) == 7
    assert {(r["panel_events"], r["panel_positives"]) for r in panel} == {("1050", "50")}
    assert "test_AP" not in panel[0]
    scenario = first / "authchain/heldout_techniques.csv"
    assert scenario.is_file(), "the separately audited AuthChain comparison is mandatory"
    with scenario.open(newline="") as f:
        fixtures = list(csv.DictReader(f))
    withheld = [row for row in fixtures if row["status"] == "withheld_source_conflict"]
    assert {(r["fixture"], r["arm"]) for r in withheld} == {("v1", "star_tgn"), ("v2", "star_tgn")}
    assert all(row["mean_average_precision"] == "" for row in withheld)
    assert {r["validation_budget_per_million"] for r in fixtures} == {"50000"}
    result = launch(first)
    assert result.returncode != 0 and "exists" in result.stderr.lower()
    assert tree(first) == assets
    # Delete only this test's own published output, never the project's presentation.
    assert first.resolve().parent == tmp_path.resolve() and first.name == "disposable-results"
    shutil.rmtree(first)
    assert not first.exists()
    result = launch(first)
    assert result.returncode == 0, result.stdout + result.stderr
    assert tree(first) == assets


def test_missing_required_archive_does_not_publish_partial_result(tmp_path):
    assert SCRIPT.is_file(), "presentation rebuild script is required"
    copy = tmp_path / "scripts" / SCRIPT.name
    copy.parent.mkdir()
    shutil.copyfile(SCRIPT, copy)
    out = tmp_path / "results"
    result = launch(out, copy)
    assert result.returncode != 0
    assert "results_final_delivery" in result.stderr
    assert not out.exists()
