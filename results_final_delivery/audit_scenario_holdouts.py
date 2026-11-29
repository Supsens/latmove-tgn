"""Audit the historical AuthChain comparison using only passive, saved experiment data."""

import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("gru", "rarity", "star_tgn", "tgn", "xgboost_scenario")
SEEDS = tuple(range(42, 47))
FAMILIES = ("DCOM", "PassTheHash", "SSH", "WMI")
METRICS = (
    "average_precision",
    "f1",
    "unseen_technique_recall",
    "true_edge_coverage",
    "exact_path_recovery",
)
PINS = {
    "v1": (
        "authchain",
        "60a71ed526c4fafc9f4b1690375ee52301151a2643094a7e777e60fab77e6c08",
        "180473ff7517921a4540328b3a4094507dc2a6ad9c0235748e972af7689d189b",
    ),
    "v2": (
        "authchain-v2",
        "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825",
        "3c6f991758a30c45908f64f8c129baab8dd1b670d27398eae21fbdaa49bc6561",
    ),
}


def check(value, detail):
    if not value:
        raise ValueError(detail)


def close(a, b):
    return math.isclose(float(a), float(b), abs_tol=1e-12, rel_tol=1e-12)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def curve_ap(precision, recall):
    check(
        len(precision) == len(recall) >= 2 and close(recall[0], 1) and close(recall[-1], 0),
        "incomplete archived PR curve",
    )
    check(
        all(0 <= i <= 1 for i in [*precision, *recall])
        and all(a >= b for a, b in itertools.pairwise(recall)),
        "invalid PR curve",
    )
    return math.fsum(
        (a - b) * p for (a, b), p in zip(itertools.pairwise(recall), precision[:-1], strict=True)
    )


def read_csv(path):
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"), newline="")))


def audit(version, pins):
    slug, raw_hash, index_hash = pins
    data = ROOT / "data/scenarios" / slug
    events = data / "authchain.csv"
    index = ROOT / "results_final_matrix/scenario" / f"{version}_combined_50k.csv"
    check(
        sha(events.read_bytes()) == raw_hash and sha(index.read_bytes()) == index_hash,
        "changed historical snapshot",
    )
    ds = json.loads((data / "authchain_manifest.json").read_bytes())
    raw = read_csv(events)
    check(
        ds["sha256"] == raw_hash
        and set(ds["unseen_techniques"]) == set(FAMILIES)
        and ds["event_count"] == len(raw),
        "unexpected scenario protocol",
    )
    cut = ds["validation_end"]
    cells = {}
    for family in FAMILIES:
        check(
            all(int(e["timestamp"]) >= cut for e in raw if e["technique"] == family),
            "family present before cutoff",
        )
        kept = [
            e
            for e in raw
            if int(e["timestamp"]) >= cut
            and (not int(e["is_malicious"]) or e["technique"] in {*ds["known_techniques"], family})
        ]
        pos = [e for e in kept if int(e["is_malicious"])]
        check({e["technique"] for e in pos} == {family}, "unexpected test positives")
        cells[family] = (len(kept), len(pos), len({e["path_id"] for e in pos}))
    rows = [r for r in read_csv(index) if r["model_name"] in ARMS]
    keys = [(r["model_name"], int(r["seed"]), r["held_out_technique"]) for r in rows]
    check(
        len(keys) == 100 and set(keys) == set(itertools.product(ARMS, SEEDS, FAMILIES)),
        "unmatched or repeated cell",
    )
    counts = dict.fromkeys(ARMS, 0)
    conflicts = dict.fromkeys(ARMS, 0)
    fingerprints = hashlib.sha256()
    for r in sorted(rows, key=lambda row: row["run_id"]):
        arm, seed, family = r["model_name"], int(r["seed"]), r["held_out_technique"]
        n, p, paths = cells[family]
        check(
            int(r["alert_budget_per_million"]) == 50000
            and int(r["test_event_count"]) == n
            and int(r["test_path_count"]) == paths == 30,
            "index cohort mismatch",
        )
        check(all(0 <= float(r[m]) <= 1 for m in METRICS), "invalid archived metric")
        # The version-specific mirrors retained the first three seeds of four shared arms.
        # Other similarly named archives contain different numerical results: never fall back.
        if arm == "xgboost_scenario" or seed not in (42, 43, 44):
            continue
        folder = ROOT / "artifacts" / f"scenario-runs-{version}" / r["run_id"]
        evidence = []
        for file in ("manifest", "event_metrics", "path_metrics"):
            blob = (folder / f"{file}.json").read_bytes()
            fingerprints.update(f"{r['run_id']}:{file}:{sha(blob)}\n".encode())
            evidence.append(json.loads(blob))
        manifest, em, pm = evidence
        check(
            manifest["run_id"] == r["run_id"]
            and manifest["scenario_digest"] == raw_hash
            and manifest["held_out_technique"] == family
            and manifest["model_name"] == arm
            and manifest["seed"] == seed
            and manifest["validation_end"] == cut
            and manifest["standardize_features"]
            and manifest["alert_budget_per_million"] == 50000,
            "archived model protocol mismatch",
        )
        check(
            em["tp"] + em["fn"] == p and em["fp"] + em["tn"] == n - p, "confusion cohort disagrees"
        )
        ap = curve_ap(em["pr_precision"], em["pr_recall"])
        check(close(ap, em["average_precision"]), "primitive PR curve is internally inconsistent")
        agrees = (
            em["tp"] + em["fp"] == int(r["alert_count"])
            and close(ap, r["average_precision"])
            and all(close((em if m in em else pm)[m], r[m]) for m in METRICS)
        )
        if not agrees:
            # Fail closed on unexpected divergence, and suppress the entire arm if the
            # retained source versions disagree. Do not select the higher-scoring source.
            check(arm == "star_tgn", "unexpected conflict between index and original curves")
            conflicts[arm] += 1
        counts[arm] += 1
    check(
        conflicts["star_tgn"] == 12, "historical STAR conflict changed; review before publication"
    )
    table = []
    for arm in ARMS:
        group = [r for r in rows if r["model_name"] == arm]
        table.append(
            {
                "fixture": version,
                "arm": arm,
                "cells": len(group),
                "pr_curves_checked": counts[arm],
                "conflicting_curves": conflicts[arm],
                "validation_budget_per_million": 50000,
                "status": "withheld_source_conflict" if conflicts[arm] else "historical_index",
                **{
                    "mean_" + m: ""
                    if conflicts[arm]
                    else statistics.fmean(float(r[m]) for r in group)
                    for m in METRICS
                },
            }
        )
    return table, {
        "dataset_sha256": raw_hash,
        "cell_index_sha256": index_hash,
        "test_event_positive_path_counts": cells,
        "corroborating_primitive_file_set_sha256": fingerprints.hexdigest(),
    }


def build(out):
    if out.exists():
        raise FileExistsError(out)
    tables, sources = [], {}
    for version, pins in PINS.items():
        rows, sources[version] = audit(version, pins)
        tables.extend(rows)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=tables[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(tables)
    payload = stream.getvalue().encode()
    receipt = {
        "schema": "authchain-historical/v1",
        "indexed_cells": sum(r["cells"] for r in tables),
        "pr_curves_checked": sum(r["pr_curves_checked"] for r in tables),
        "sources": sources,
        "output_sha256": {"comparison.csv": sha(payload)},
        "limits": "Controlled in-project fixtures; reused streams/seeds, not real incidents "
        "or independent sites. Mean exact recovery requires an ordered path match. "
        "Metrics are archived: PR curves additionally "
        "reintegrated for 96 cells; 72 corroborated the index and 24 STAR-TGN cells disagreed. "
        "Both full STAR-TGN arm means are withheld. Other index-only values are not rescored "
        "predictions, training or a new holdout.",
    }
    out.mkdir(parents=True)
    (out / "comparison.csv").write_bytes(payload)
    (out / "receipt.json").write_bytes(
        (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    build(parser.parse_args().out)
