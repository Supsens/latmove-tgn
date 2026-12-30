"""Verify byte identity for the bundled publication aggregates (stdlib only)."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parent
args = argparse.ArgumentParser(description=__doc__)
args.add_argument("--repository", type=Path, help="also verify original repository files")
opt = args.parse_args()
members = json.loads((root / "evidence-index.json").read_text())["members"]
def check(path, expected):
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError(f"Digest mismatch: {path}")
for item in members:
    check(root / "evidence" / item["name"], item["sha256"])
    if opt.repository:
        check(opt.repository / item["repository_path"], item["sha256"])
def rows(name):
    with (root / "evidence" / name).open(encoding="utf-8-sig", newline="") as fp:
        return list(csv.DictReader(fp))
shadow = rows("supervised-shadow.csv")
mr=rows("multisite-ranking.csv"); ms=rows("multisite-seeds.csv"); mc=rows("multisite-chain.csv")
assert len(mr)==60 and len(ms)==60 and len(mc)==12 and len(rows("multisite-contrasts.csv"))==25
for x in mr:
    assert int(x["misses"])+int(x["matches"])==int(x["positives"])
    assert int(x["unmatched"])+int(x["matches"])==int(x["alerts"])
    panel=[z for z in mr if all(z[k]==x[k] for k in ("regime","cohort","endpoint"))]
    assert len(panel)==6 and int(x["rank"])==1+sum(float(z["average_precision"])>float(x["average_precision"])+1e-12 for z in panel)
for x in mc:
    assert int(x["chains"])==int(x["missed_chains"])+int(x["any_edge_alerted"])==10637
    assert x["strict_host_contiguous_denominator"]=="0" and not x["strict_host_contiguous_all_members_alerted"]
assert len(shadow)==15
for r in shadow:
    assert int(r["matches"])+int(r["unmatched"])==int(r["alerts"])
    assert int(r["matches"])+int(r["misses"])==int(r["positives"])
fresh = rows("fresh-corpus-ranking.csv")
coverage = rows("fresh-corpus-coverage.csv")
groups = {(r["source"],r["cohort"]) for r in fresh}
assert groups=={(r["source"],r["cohort"]) for r in coverage if r["status"]=="ranked"}
for group in groups:
    batch=[r for r in fresh if (r["source"],r["cohort"])==group]
    assert len(batch)==len({r["arm"] for r in batch})==5 and len({(r["events"],r["positives"]) for r in batch})==1
    for r in batch:
        assert int(r["rank"]) == 1+sum(float(s["average_precision"])>float(r["average_precision"])+1e-12 for s in batch)
        assert int(r["matches"])+int(r["unmatched"])==int(r["alerts"])
        assert int(r["matches"])+int(r["misses"])==int(r["positives"])
for name, n, positives, cap in (("simulation-full.csv", 90000, 42300, 18),
                                  ("lanl-full-seed42.csv", 250050, 50, 100)):
    data = rows(name)
    if not data: raise ValueError(f"No rows in {name}")
    for r in data:
        assert (int(r["test_events"]), int(r["test_positives"]), int(r["validation_cap"])) == (n, positives, cap)
        assert int(r["validation_alerts"]) <= cap
        assert int(r["tp"]) + int(r["fn"]) == positives
        assert int(r["tp"]) + int(r["fp"]) == int(r["test_alerts"])
        assert 0 <= float(r["test_AP"]) <= 1
panel=rows("kev-lanl-panel.csv")
assert len(panel)==7 and all((r["panel_events"],r["panel_positives"])==("1050","50") for r in panel)
scenario=rows("authchain-index.csv")
assert len(scenario)==10 and sum(int(r["cells"]) for r in scenario)==200
assert sum(int(r["pr_curves_checked"]) for r in scenario)==96
assert sum(int(r["conflicting_curves"]) for r in scenario)==24
assert all(not r["mean_average_precision"] for r in scenario if r["status"]=="withheld_source_conflict")
assert sum(r["status"]=="withheld_source_conflict" for r in scenario)==2
external_rows = rows("simulation-full.csv")
transfer = rows("simulation-kev-panel.csv")
assert len({r["model"] for r in external_rows}) == len(external_rows) == 18
assert len(transfer) == 20 and {r["model"] for r in transfer} == (
    {r["model"] for r in external_rows} | {"kev_released", "kev_frozen_lanl"})
assert all((r["rows"], r["positives"]) == ("512", "250")
           and float(r["prevalence"]) == 250/512 and 0 <= float(r["sample_AP"]) <= 1
           for r in transfer)
queue = rows("lanl-kev-queue.csv")
for split, n, k in (("validation", 100, 35), ("test", 152, 37)):
    subset = [r for r in queue if r["split"] == split]
    assert len(subset) == 4 and {r["method"] for r in subset} == {
        "xgboost", "base_tgn", "kev_released", "kev_tuned"}
    assert all((int(r["queue_events"]), int(r["queue_positives"])) == (n, k)
               and 0 <= float(r["within_queue_AP"]) <= 1 for r in subset)
fusion = rows("score-fusion-comparison.csv")
path_cells = rows("path-generalization-seeds.csv")
path_groups = rows("path-generalization-family.csv")
assert len(path_cells) == 80 and len(path_groups) == 16
assert len({(x["fixture"], x["family"], x["arm"], x["seed"]) for x in path_cells}) == 80
direct = [x for x in path_cells if x["source_grade"] == "direct_saved_path_ids_plus_index"]
assert len(direct) == 48 and sum(int(x["exact_paths"]) for x in direct) == 0
assert all(x["entry_in_paths"] == x["prefix2_at_start"] == "" for x in path_cells if x not in direct)
assert {(x["fixture"], x["family"], x["arm"], x["seed"]) for x in path_cells
        if int(x["exact_paths"]) > 0} == {("v2", "DCOM", "tgn", "46"), ("v2", "PassTheHash", "tgn", "46")}
for fg in path_groups:
    cells = [x for x in path_cells if all(x[k] == fg[k] for k in ("arm", "family", "fixture"))]
    assert len(cells) == 5 and sum(int(x["true_paths"]) for x in cells) == 150
    for name in ("hit_paths", "covered_edges", "exact_paths", "entry_in_paths", "prefix2_at_start"):
        assert int(fg[name]) == sum(int(x[name] or 0) for x in cells)
contrasts = rows("score-fusion-contrasts.csv")
assert len(fusion) == 14 and len(contrasts) == 4
for study, n, positives, cap in (("lanl", 250050, 50, 33), ("external", 90000, 42300, 6)):
    arms = {r["arm"]: r for r in fusion if r["study"] == study}
    assert set(arms) == {"raw_lr", "raw_tgn", "raw_xgb", "meta_lr", "meta_lr_tgn",
                         "meta_lr_xgb", "meta_lr_xgb_tgn"}
    for r in arms.values():
        assert (int(r["test_events"]), int(r["test_positives"]), int(r["suffix_cap"])) == (n, positives, cap)
        assert int(r["tp"]) + int(r["fp"]) == int(r["test_alerts"])
        assert int(r["tp"]) + int(r["fn"]) == positives
    pairs = [r for r in contrasts if r["study"] == study]
    assert len(pairs) == 2
    for p in pairs:
        delta = float(arms[p["left"]]["test_AP"]) - float(arms[p["right"]]["test_AP"])
        assert abs(delta - float(p["delta_AP"])) < 1e-12
print(f"OK: {len(members)} aggregate digests; 18 full simulation arms, 20 matched sample arms, "
      "eight LANL queue rows, seven LANL panel rows and fourteen learned-fusion/control rows.")
print("This checks packaged aggregates, not raw predictions or model training.")
