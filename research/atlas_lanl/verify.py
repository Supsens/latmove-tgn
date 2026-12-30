"""Independent arithmetic and integrity checks requiring only this directory and Python."""

import csv
import hashlib
import json
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent


def check(condition, field):
    if not condition:
        raise ValueError("Inconsistent " + field)


def rates(row, positives, total):
    tp, fp, tn, fn = (int(row[k]) for k in ("tp", "fp", "tn", "fn"))
    check(tp + fn == positives and fp + tn == total - positives, "counts")
    check(tp + fp == int(row["alerts"]), "queue")
    check(math.isclose(float(row["f1"]), 2 * tp / (2 * tp + fp + fn)), "F1")
    check(math.isclose(float(row["fpr"]), fp / (fp + tn)), "FPR")
    check((row["delay"] in ("", None)) == (tp == 0), "first-hit availability")


def verify(folder=HERE):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    for name, digest in receipt["outputs"].items():
        check(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, name)
    data = json.loads((folder / "audit.json").read_bytes())
    models = {m["id"]: m for m in data["models"]}
    for row in models.values():
        rates(row, data["positives"], data["events"])
    for case in data["cases"]:
        check(case["scores"][case["model"]]["alert"], "case queue")
        for key, model in models.items():
            point = case["scores"][key]
            value, cutoff = point["score"], model["threshold"]
            flag = value > cutoff if model["operator"] == ">" else value >= cutoff
            check(flag == point["alert"], "decision")
        for e in case["prior"]:
            check(e["time"] < case["time"], "prior time")
            check(
                {e["source"], e["destination"]} & {case["source"], case["destination"]}, "endpoints"
            )
        count = 0
        for flow in case["flows"]:
            check(
                flow["start"] == case["time"] - flow["seconds"] and flow["end"] == case["time"],
                "completion window",
            )
            check(count <= flow["count"] and 0 <= flow["tcp"] + flow["udp"] <= 1, "flow totals")
            count = flow["count"]
        check(not case["tagged"] or count == 0, "coverage")
    old = data["historical"]
    with (folder / "historical.csv").open(newline="", encoding="utf8") as stream:
        seeds = list(csv.DictReader(stream))
    for row in seeds:
        rates(row, old["positives"], old["events"])
    for arm in old["models"]:
        rows = [r for r in seeds if r["id"] == arm["id"]]
        check(len(rows) == old["seeds"] == len({r["seed"] for r in rows}), "seed inventory")
        for key in ("ap", "f1", "fpr"):
            check(math.isclose(arm[key], sum(float(r[key]) for r in rows) / len(rows)), key)
        check(math.isclose(arm["medianF1"], median(float(r["f1"]) for r in rows)), "median F1")
        check(arm["hitSeeds"] == sum(int(r["tp"]) > 0 for r in rows), "hit seeds")
    return len(models), len(data["cases"]), len(seeds)


if __name__ == "__main__":
    models, cases, runs = verify()
    print(f"Checked {models} models, {cases} alert examples and {runs} historical rows.")
