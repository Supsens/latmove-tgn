"""Validate full-period evidence, reconstruct all reported measurements with Python 3.11."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
from collections import Counter
from fractions import Fraction
from pathlib import Path

from measures import NAMES, check, summarize

HERE = Path(__file__).resolve().parent
DESIGN = "f8f5bf9019b3d6f21dbb25cb0f36b9b90e8c805b35110e2c2a726357edde56e8"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def validate_records(book, info):
    check(book["names"] == list(NAMES), "Panel")
    keep = ("id", "tick", "src", "dst")
    tags = book["references"]
    check([{k: r[k] for k in keep} for r in tags] == info["tags"], "Unique references")
    check({r["id"] for r in book["ambiguous"]} <= set(info["ambiguous_ids"]), "Ambiguous ids")
    refs = tags + book["ambiguous"]
    check(len({r["id"] for r in refs}) == len(refs), "Annotation collision")
    check(len({(r["day"], r["row"]) for r in refs}) == len(refs), "Remote query collision")
    for r in refs:
        d = r["day"]
        first = info["days"][d]["first_id"]
        check(
            r["tick"] // 86400 == d >= 1 and r["tick"] >= 147600 and r["src"] != r["dst"],
            "Remote time",
        )
        check(
            first <= r["id"] < first + info["counts"][d]
            and 0 <= r["row"] < book["daily"][d - 1]["meta"]["remote"],
            "Query order",
        )
        check(
            len(r["scores"]) == len(NAMES)
            and all(math.isfinite(z) and z >= 0 for z in r["scores"]),
            "Query scores",
        )
    cal = book["calibration"]
    n = info["windows"]["calibration"]["remote"]
    check(
        cal["remote"] == n
        and cal["rows"] == info["windows"]["calibration"]["rows"]
        and cal["period"]["begin"] == 115200
        and cal["period"]["end"] == 147600
        and not cal["references"]
        and not cal["ambiguous"],
        "Calibration scope",
    )
    cap = n // 1000
    check(cap == book["cap"] > 0, "Budget")
    for i, name in enumerate(NAMES):
        rule = book["policies"][name]
        check(math.isfinite(rule["score"]) and rule["score"] >= 0, "Calibration threshold")
        a, t = rule["above"], rule["equal"]
        check(0 <= a < cap <= a + t <= n and rule["inclusive"] == (a + t == cap), "Tie policy")
        check(rule["alerts"] == (a + t if rule["inclusive"] else a), "Tie decisions")
        check(
            book["levels"][name] == sorted({r["scores"][i] for r in refs}, reverse=True),
            "Tagged landmarks",
        )
    check(len(book["daily"]) == len(info["days"]) - 1, "End of release")
    for d, day in enumerate(book["daily"], 1):
        meta = day["meta"]
        item = info["days"][d]
        exp = {k: item[k] for k in ("rows", "remote")}
        if d == 1:
            for k in exp:
                exp[k] += info["days"][0][k] - info["windows"]["fit"][k] - cal[k]
        n = exp["remote"]
        check(
            all(meta[k] == v for k, v in exp.items())
            and meta["period"]
            == dict(
                day=d,
                begin=max(d * 86400, 147600),
                end=(d + 1) * 86400,
                expected=n,
                rows=exp["rows"],
            ),
            "Day counts",
        )
        e = day["exposure"]
        check(
            len(e) == 4
            and sum(e) == n
            and min(e) >= 0
            and (meta["newSource"], meta["newDestination"], meta["newEither"])
            == (e[1] + e[3], e[2] + e[3], n - e[0]),
            "Host exposure counts",
        )
        check(0 <= meta["failures"] <= n and 0 <= meta["unknown"] <= n, "Outcome counts")
        for i, name in enumerate(NAMES):
            m = day["models"][name]
            rule = book["policies"][name]
            check(0 <= m["high"] <= m["high"] + m["boundary"] <= n, "Threshold counts")
            check(
                len(m["alerts"]) == 4
                and all(0 <= x <= y for x, y in zip(m["alerts"], e, strict=True))
                and sum(m["alerts"]) == m["high"] + rule["inclusive"] * m["boundary"],
                "Day alerts",
            )
            scores = Counter(r["scores"][i] for r in refs if r["day"] == d)
            levels = book["levels"][name]
            check(len(levels) == len(m["above"]) == len(m["equal"]), "Rank shape")
            end = 0
            for level, a, t in zip(levels, m["above"], m["equal"], strict=True):
                check(end <= a <= a + t <= n and t >= scores[level], "Monotonic ranks")
                if level == rule["score"]:
                    check((a, t) == (m["high"], m["boundary"]), "Threshold rank")
                elif level > rule["score"]:
                    check(a + t <= m["high"], "High boundary")
                else:
                    check(a >= m["high"] + m["boundary"], "Low boundary")
                end = a + t


def exact_ap(book, model, end):
    """A second implementation gives each relevant item its group's full precision."""
    name = NAMES[model]
    selected = [r["scores"][model] for r in book["references"] if r["day"] < end]
    days = [d["models"][name] for d in book["daily"] if d["meta"]["period"]["day"] < end]
    where = {z: i for i, z in enumerate(book["levels"][name])}

    def precision(z):
        j = where[z]
        return Fraction(
            sum(s >= z for s in selected), sum(d["above"][j] + d["equal"][j] for d in days)
        )

    return float(sum(precision(s) for s in selected) / len(selected))


def verify(folder, horizon):
    receipt = read(folder / "receipt.json")
    spec = receipt["definition"]
    fit = receipt["fit"]
    check(
        sha(HERE / "DESIGN.md") == DESIGN == spec["design"]
        and sha(HERE / "report.py") == receipt["report"]
        and sha(HERE / "measures.py") == receipt["measures"],
        "Definition or analysis changed",
    )
    for key, path in {
        "forecast": HERE / "forecast.py",
        "run": HERE / "run.py",
        "stream": HERE.parent / "atlas_horizon/horizon.py",
        "history": HERE.parent / "atlas_continuous/history.py",
    }.items():
        check(sha(path) == spec["code"][key], "Changed " + key)
    meta = read(horizon / "receipt.json")
    info = read(horizon / "inventory.json")
    check(
        meta["private_inventory"] == spec["inventory"]
        and meta["outputs"]["inventory.json"] == sha(horizon / "inventory.json"),
        "Input horizon",
    )
    check(
        not info["pilot"]
        and not fit["pilot"]
        and len(info["tags"]) == 700
        and len(info["days"]) >= 58
        and info["windows"]["fit"]["remote"] == fit["n"]
        and fit["targets"] == 262144,
        "Pilot or changed fit",
    )
    check(
        fit["width"] == info["auth_count"] + info["logon_count"] + 4
        and len(fit["positionHash"]) == 64
        and fit["classes"] > 1,
        "Fit vocabulary",
    )
    for seed in ("42", "43", "44"):
        m = fit["models"][seed]
        check(
            sha(folder / f"graph-{seed}.npz") == m["sha"]
            and len(m["losses"]) == 8
            and all(z > 0 and math.isfinite(z) for z in m["losses"]),
            "Model",
        )
    check(
        sha(folder / "ranks.json.gz") == receipt["ledger"]
        and sha(folder / "summary.json") == receipt["summary"],
        "Changed evidence",
    )
    book = json.loads(gzip.decompress((folder / "ranks.json.gz").read_bytes()))
    validate_records(book, info)
    result = summarize(book)
    check(result == read(folder / "summary.json"), "Measurement mismatch")
    for col, name in enumerate(NAMES):
        for end, k in [(30, "through30"), (len(info["days"]), "full")]:
            v = result[k][name]
            check(abs(v["ap"] - exact_ap(book, col, end)) <= 1e-14, "Exact AP")
            check(
                v["tags"] == 700 and v["sources"] == 4 and v["alerts"] >= v["hits"], "Panel scope"
            )
        check(
            result["tail"][name]["n"] == info["windows"]["tail"]["remote"]
            and result["tail"][name]["alerts"] >= 0
            and result["tail"][name]["deltaAP"] <= 1e-15,
            "Unannotated tail",
        )
    print(
        "Verified",
        result["full"]["recent"]["n"],
        "remote queries, six scorers,",
        len(book["daily"]),
        "days, 700 tags and",
        len(book["ambiguous"]),
        "alternatives.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--results", type=Path, default=HERE / "results")
    p.add_argument("--horizon", type=Path, default=HERE.parent / "atlas_horizon/results")
    opt = p.parse_args()
    verify(opt.results, opt.horizon)
