"""Render manuscript table bodies from archived results; do not rerun models."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

CANONICAL = {
    "tgn": "Base TGN",
    "tgn_no_memory": "No memory",
    "tgn_no_time": "No time encoding",
    "tgn_no_edge_features": "No edge features",
}
FLOW = {
    "tgn_attn": "Attention-TGN",
    "gru": "GRU",
    "tgn_gru_mean": "Exact expert mean",
    "star_tgn_hybrid": "Learned hybrid",
    "star_tgn_hybrid_no_risk": "Hybrid, no risk",
    "star_tgn_hybrid_no_path": "Hybrid, no path",
    "star_tgn_hybrid_no_sequence": "Hybrid, no sequence",
    "tgn": "Base TGN",
    "rarity": "Pair rarity",
    "isolation_forest": "Isolation Forest",
    "xgboost_supervised": "XGBoost (supervised)",
}
BUDGETS = (100, 1000, 10000)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def verify(path, digest):
    seen = hashlib.sha256(path.read_bytes()).hexdigest()
    if seen != digest:
        raise ValueError(f"Artifact hash mismatch: {path}")


def fmt(x, decimals=6):
    return f"{float(x):.{decimals}f}"


def count(x):
    return f"{int(x):,}"


def delay(x):
    return r"\na" if x in (None, "") else f"{int(float(x)):,}"


def block(name, rows):
    body = "\n".join(
        row if isinstance(row, str) else " & ".join(row) + r" \\"
        for row in rows
    )
    return "\\newcommand{\\" + name + "}{%\n" + body + "\n}\n"


def generate(root):
    phase2 = root / "docs/phase2/evidence"
    canonical_dir = phase2 / "session-03/analysis"
    canonical_identity = read_json(canonical_dir / "analysis_manifest.json")
    for name, digest in canonical_identity["artifact_hashes"].items():
        verify(canonical_dir / name, digest)
    canonical = read_csv(canonical_dir / "summary.csv")
    per_seed = read_csv(canonical_dir / "per_seed.csv")
    assert len(per_seed) == 60
    yield block("CanonicalPrimary", (
        [CANONICAL[r["model"]], fmt(r["validation_ap_mean"]),
         fmt(r["average_precision_mean"]) + r" $\pm$ " + fmt(r["average_precision_sd"]),
         fmt(r["precision_mean"], 5), fmt(r["recall_mean"], 3),
         f'{float(r["observed_test_alerts_per_million_mean"]):,.1f}']
        for r in canonical if r["budget_per_million"] == "1000"
    ))
    yield block("CanonicalSensitivity", (
        [CANONICAL[r["model"]], count(r["budget_per_million"]), fmt(r["precision_mean"], 5),
         fmt(r["recall_mean"], 3), f'{float(r["observed_test_alerts_per_million_mean"]):,.1f}',
         f'{float(r["false_alerts_per_million_mean"]):,.1f}']
        for r in canonical
    ))
    primary_by_seed = [r for r in per_seed if r["budget_per_million"] == "1000"]
    assert len(primary_by_seed) == 20
    yield block("CanonicalBySeed", (
        [CANONICAL[r["model"]], r["seed"], fmt(r["average_precision"]), count(r["tp"]),
         count(r["fp"]), fmt(r["precision"], 5), fmt(r["recall"], 2),
         delay(r["detection_delay_seconds"])]
        for r in primary_by_seed
    ))
    paired = read_json(canonical_dir / "paired.json")
    yield block("CanonicalBounds", (
        [CANONICAL[r["model_a"]], f'{r["mean_ap_difference"]:+.6f}',
         f'[{fmt(r["ci95"][0])}, {fmt(r["ci95"][1])}]',
         f'[{fmt(r["familywise_ci95"][0])}, {fmt(r["familywise_ci95"][1])}]']
        for r in paired
    ))

    notebook = phase2 / "notebook-20261115"
    inventory = read_json(phase2 / "kaggle-task1-20261124/audited-inventory.json")
    sources = {}
    for key, item in inventory["sources"].items():
        path = root / item["path"]
        verify(path, item["sha256"])
        sources[key] = {r["run_id"]: r for r in read_json(path)["verified_runs"]}
    runs = {}
    for item in inventory["runs"]:
        if item["state"] == "verified":
            run = sources[item["source"]][item["run_id"]]
            assert run["complete_sha256"] == item["complete_sha256"]
            assert run["tp"] + run["fn"] == 50 and run["fp"] + run["tn"] == 250000
            assert item["run_id"] not in runs
            runs[item["run_id"]] = run
    assert len(runs) == inventory["verified_focused"]

    def flow_cell(method, seed):
        r = runs.get(f"{method}-s{seed}")
        return (f'{fmt(r["average_precision"])} / {count(r["tp"])} / {count(r["fp"])}'
                if r else r"\na")

    yield block("FlowPrimary", (
        [label] + [flow_cell(method, seed) for seed in (42, 43, 44)]
        for method, label in FLOW.items()
    ))
    focus = [[sum(f"{m}-s{s}" in runs for m in methods) for s in range(42, 47)]
             for methods in (list(FLOW)[:7], list(FLOW))]
    assert sum(focus[0]) == inventory["verified_core"]
    yield block("FlowCoverage", (
        [label] + [f"{c}/{expected}" for c in counts] + [f"{sum(counts)}/{expected*5}"]
        for label, expected, counts in zip(("Core", "Focused"), (7, 11), focus, strict=True)
    ))

    rate_rows = {}
    for slug in ("flow-report-seed42-complete", "flow-report-s43-slice02"):
        path = notebook / slug
        for name, digest in read_json(path / "report-manifest.json")["files"].items():
            verify(path / name, digest)
        for r in read_csv(path / "operating-points.csv"):
            k = (r["run_id"], int(r["validation_budget_per_million"]))
            if k in rate_rows:
                assert rate_rows[k] == r
            rate_rows[k] = r

    def rate(method, seed, budget):
        return rate_rows[(f"{method}-s{seed}", budget)]

    def abbreviated(label):
        return {"Exact expert mean": "Exact mean", "Learned hybrid": "Hybrid"}.get(label, label)

    paired_rates = [(seed, b, abbreviated(FLOW[m]), rate(m, seed, b))
                    for seed in (42, 43) for b in BUDGETS
                    for m in ("tgn_gru_mean", "star_tgn_hybrid")]
    yield block("FlowPairSensitivity", (
        [str(seed), count(b), label, count(r["tp"]), count(r["fp"]),
         fmt(r["precision"], 5), f'{float(r["test_alerts_per_million"]):,.1f}',
         delay(r["detection_delay_seconds"])]
        for seed, b, label, r in paired_rates
    ))
    yield block("FlowSeedTwoSensitivity", (
        [label] + [f'{count(r["tp"])} / {count(r["fp"])}' for r in
                   (rate(m, 42, 100), rate(m, 42, 1000), rate(m, 42, 10000))]
        for m, label in FLOW.items()
    ))
    cpu = read_json(root / "results_tgn_jev_study/robustness_cpu/summary.json")
    assert [r["seed"] for r in cpu["runs"]] == list(range(42, 47))
    yield block("CpuReplications", (
        [label, fmt(r["reused_positive_features"]), fmt(r["recomputed_features"]),
         f'{r["change"]:+.6f}']
        for label, r in [(str(row["seed"]), row) for row in cpu["runs"]] +
        [("Mean", cpu["mean"])]
    ))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    text = "% Generated from archived result manifests by generate_tables.py.\n"
    text += "\n".join(generate(args.root))
    args.output.write_text(text, encoding="ascii")


if __name__ == "__main__":
    main()
