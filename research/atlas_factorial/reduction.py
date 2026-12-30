"""Portable reduction of complete, tie-inclusive ranks to factorial summaries."""

import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "atlas_continuous"
DESIGN = "b523459384db4c0168ceb97d3fa7e799ef116b880266a2f4608e608ccea1f4e6"
DAYS = range(21, 30)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def audit(tags, scores, ledger, rows, key):
    require(len(scores) == len(tags) == 50 and all(0 <= s <= 1 for s in scores), "Scores")
    require([row["day"] for row in ledger] == list(DAYS), "Day sequence")
    for row in ledger:
        d = row["day"]
        require(row["rows"] == rows[d][key], "Wrong population size")
        require(len(row["above"]) == len(row["equal"]) == len(tags), "Missing rank or tie")
        pairs = {}
        for i, score in enumerate(scores):
            pair = (row["above"][i], row["equal"][i])
            require(pairs.setdefault(score, pair) == pair, "Tag ties disagree")
        last = 0
        for score, (g, e) in sorted(pairs.items(), reverse=True):
            require(last <= g <= g + e <= row["rows"], "Ranking order")
            need = sum(t["day"] == d and score == s for t, s in zip(tags, scores, strict=True))
            require(e >= need, "Tag absent from own tie")
            last = g + e


def ap(tags, scores, days, omit=None):
    included = [i for i, r in enumerate(tags) if r["day"] != omit]
    require(included, "No tags")
    terms = []
    for i in included:
        rank = sum(d["above"][i] + d["equal"][i] for d in days if d["day"] != omit)
        hits = sum(scores[j] >= scores[i] for j in included)
        require(rank >= hits > 0, "Bad precision")
        terms.append(hits / rank)
    return math.fsum(terms) / len(included)


def changes(values, scale):
    require(scale in ("ap", "log10"), "Scale")
    a, b, c, d = values if scale == "ap" else [math.log10(x) for x in values]
    require(b <= a + 1e-14 and d <= c + 1e-14, "Queue monotonicity")
    hs, hf, qs, qf = c - a, d - b, b - a, d - c
    require(abs((hf - hs) - (qf - qs)) < 1e-12, "Interaction disagreement")
    require(abs((hs + hf + qs + qf) / 2 - (d - a)) < 1e-12, "Not additive")
    return dict(
        historyAtSample=hs,
        historyAtCensus=hf,
        queueAtSample=qs,
        queueAtCensus=qf,
        historyMean=(hs + hf) / 2,
        queueMean=(qs + qf) / 2,
        interaction=hf - hs,
        total=d - a,
    )


def summarize(archive):
    files = {
        p.name: p
        for p in [
            HERE / "score.py",
            HERE / "reduction.py",
            BASE / "history.py",
            BASE / "census.py",
            BASE / "detectors.py",
            BASE / "report.py",
            BASE / "results/summary.json",
            BASE / "results/run.json",
            BASE / "results/rank_ledger.json.gz",
        ]
    }
    require(archive["sources"] == {k: digest(p) for k, p in files.items()}, "Inputs changed")
    require(archive["design"] == digest(HERE / "DESIGN.md") == DESIGN, "Design changed")
    require({int(k) for k in archive["outputs"]} == set(DAYS), "Incomplete scoring")
    prior = json.loads(gzip.decompress(files["rank_ledger.json.gz"].read_bytes()))
    parent = json.loads(files["summary.json"].read_bytes())
    tags = prior["tags"]
    require(tags == archive["tags"] == parent["tags"], "Tag identity")
    require(
        archive["fitted"] == json.loads(files["run.json"].read_bytes())["models"], "Fitted weights"
    )
    rows = parent["coverage"]
    require(
        set(archive["models"])
        == {f"{arm}-auth-{s}" for arm in ("thin", "intact") for s in (42, 43, 44)},
        "Model list",
    )
    outputs = {}
    for key, side in archive["models"].items():
        orig = prior["models"][key]
        full = orig["cohorts"]
        partial = side["cohorts"]
        scores = side["scores"]
        all_scores = orig["tag_scores"]
        for group, n in [("sample", "sampled"), ("census", "rows")]:
            audit(tags, scores, partial[group], rows, n)
            audit(tags, all_scores, full[group], rows, n)
        for data in [partial, full]:
            for sample, pop in zip(data["sample"], data["census"], strict=True):
                for field in ("above", "equal"):
                    require(
                        all(x <= y for x, y in zip(sample[field], pop[field], strict=True)),
                        "Not nested",
                    )

        def four(omit, scores=scores, partial=partial, full=full, all_scores=all_scores):
            return [
                ap(tags, s, ledger[g], omit)
                for s, ledger in ((scores, partial), (all_scores, full))
                for g in ("sample", "census")
            ]

        values = four(None)
        require(values[2] == parent["models"][key]["sample"]["ap"], "Cell B differs")
        require(values[3] == parent["models"][key]["census"]["ap"], "Census AP differs")
        if key.startswith("thin-"):
            old = parent["models"][key]["original"]
            check = archive["parity"][key]
            require(check["n"] == 250050 and check["max_score_error"] < 1e-6, "Score mismatch")
            require(
                check["ap_error"] < 1e-12 and check["decision_changes"] == 0, "Control mismatch"
            )
            require(abs(values[0] - old["ap"]) < 1e-12, "Cell A differs")
            require(
                max(abs(x - y) for x, y in zip(orig["original"]["tags"], scores, strict=True))
                < 1e-6,
                "Tag score",
            )
        record = {"cells": values, "deleted": [four(d) for d in DAYS]}
        for unit in ("ap", "log10"):
            effect = changes(values, unit)
            deleted = [changes(z, unit) for z in record["deleted"]]
            ranges = {k: [min(z[k] for z in deleted), max(z[k] for z in deleted)] for k in effect}
            record[unit] = dict(contrast=effect, dayRange=ranges)
        outputs[key] = record
    return dict(
        order=["sample/sample", "sample/census", "intact/sample", "intact/census"],
        days=list(DAYS),
        models=outputs,
        parity=archive["parity"],
    )


def verify(out=None):
    out = out or HERE / "results"
    pins = json.loads((out / "receipt.json").read_bytes())
    require(set(pins) == {"ledger.json.gz", "summary.json"}, "Wrong inventory")
    require(all(digest(out / k) == v for k, v in pins.items()), "Output digest")
    data = json.loads(gzip.decompress((out / "ledger.json.gz").read_bytes()))
    actual = summarize(data)
    expected = json.loads((out / "summary.json").read_bytes())

    def same(x, y):
        if isinstance(x, dict):
            return x.keys() == y.keys() and all(same(x[k], y[k]) for k in x)
        if isinstance(x, list):
            return len(x) == len(y) and all(same(a, b) for a, b in zip(x, y, strict=True))
        return x == y or (isinstance(x, float) and abs(x - y) < 1e-13)

    require(same(actual, expected), "Summary mismatch")
    print("Verified 24 cells, both contrast scales and nine whole-day omissions.")
    return actual
