"""Independent arithmetic checks from small rank ledgers. No scientific libraries needed."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
VAL = 47686891
TEST = 66599593
BUDGETS = (10, 100, 1000, 10000, 66599)


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def flag(x, rule):
    return x >= rule["threshold"] if rule["inclusive"] else x > rule["threshold"]


def admitted(pair, rule):
    a, b = pair
    check(a >= 0 and b >= 0, "Invalid counts")
    return a + b * int(rule["inclusive"])


def bounds(above, ties, tag_scores, selected, capacity):
    """Sharp tagged-count interval when the review budget cuts through a score tie."""
    lower = upper = 0
    for score, k in Counter(tag_scores[i] for i in selected).items():
        p = tag_scores.index(score)
        width = ties[p]
        n = min(width, max(0, capacity - above[p]))
        lower += max(0, n - (width - k))
        upper += min(k, n)
    return [lower, upper]


def metrics(references, scores, days, rules, omit=-1, include_details=True, expand_sample=False):
    check(len(scores) == len(references), "Tag membership")
    records = [d for d in days if d["day"] != omit]
    keys = {d["day"] for d in records}
    selected = [i for i, r in enumerate(references) if r["day"] in keys]
    p = len(selected)
    n = sum(d["rows"] for d in records)
    check(0 < p < n, "Empty analysis")
    above = [sum(d["above"][i] for d in records) for i in range(len(scores))]
    ties = [sum(d["equal"][i] for d in records) for i in range(len(scores))]
    total = [a + b for a, b in zip(above, ties, strict=True)]
    mass = [sum(scores[j] >= x for j in selected) for x in scores]
    check(all(0 < mass[i] <= total[i] <= n and ties[i] >= 1 for i in selected), "Invalid rank")
    ap = math.fsum(mass[i] / total[i] for i in selected) / p
    output = dict(rows=n, tags=p, ap=ap, medianRank=median(total[i] for i in selected))
    if not include_details:
        return output
    # Descriptive ratio approximation only for the retained test sample.
    # The remote and ambiguity filters are not random divisions of that sample.
    if expand_sample:
        check((p, n, omit) == (50, 250050, -1), "Invalid expansion cohort")
        weight = (TEST - p) / (n - p)
        output["adjustedAP"] = (
            math.fsum(mass[i] / (mass[i] + weight * (total[i] - mass[i])) for i in selected) / p
        )
    output.update(
        ranks=total,
        budgets={str(k): bounds(above, ties, scores, selected, k) for k in BUDGETS if k <= n},
    )
    output["rules"] = {}
    for j, rule in enumerate(rules):
        k = sum(admitted(d["cut"][j], rule) for d in records)
        triggered = [references[i]["tick"] for i in selected if flag(scores[i], rule)]
        t = len(triggered)
        check(0 <= t <= k <= n and k - t <= n - p, "Threshold counts")
        for i in selected:
            if flag(scores[i], rule):
                check(total[i] <= k, "Rank is below a triggered cutoff")
            else:
                check(above[i] >= k, "Rank is above a missed cutoff")
        output["rules"][rule["name"]] = dict(
            threshold=rule["threshold"],
            inclusive=rule["inclusive"],
            alerts=k,
            hits=t,
            unmatched=k - t,
            precision=t / k if k else None,
            recall=t / p,
            f1=2 * t / (k + p),
            fpr=(k - t) / (n - p),
            delay=min(triggered) - min(references[i]["tick"] for i in selected) if t else None,
        )
    return output


def validate_ranks(tags, scores, days, rules):
    check([d["day"] for d in days] == list(range(21, 30)), "Missing test day")
    check(all(0 <= x <= 1 for x in scores), "Invalid tag score")
    for d in days:
        seen = {}
        check(len(d["above"]) == len(d["equal"]) == len(tags), "Malformed counts")
        for i, score in enumerate(scores):
            pair = d["above"][i], d["equal"][i]
            check(seen.setdefault(score, pair) == pair, "Inconsistent score tie")
        earlier = 0
        for value, (a, b) in sorted(seen.items(), reverse=True):
            check(earlier <= a <= a + b <= d["rows"], "Nonmonotone threshold counts")
            check(
                b
                >= sum(
                    x == value and tag["day"] == d["day"]
                    for x, tag in zip(scores, tags, strict=True)
                ),
                "Missing tag from tie",
            )
            earlier = a + b
        check(len(d["cut"]) == len(rules), "Missing thresholds")
        for cut, rule in zip(d["cut"], rules, strict=True):
            count = admitted(cut, rule)
            check(sum(cut) <= d["rows"], "Too many alerts")
            for value, (a, b) in seen.items():
                check(a + b <= count if flag(value, rule) else a >= count, "Bad tag boundary")


def summarize(info, ledger):
    tags = ledger["tags"]
    rows = info["coverage"]
    check(len(rows) == 30 and [r["day"] for r in rows] == list(range(30)), "Coverage horizon")
    for start, stop, targets, retained, truth in [
        (0, 14, 101469323, 100598, 598),
        (14, 21, VAL, 100052, 52),
        (21, 30, TEST, 250050, 50),
    ]:
        check(
            [sum(r[f] for r in rows[start:stop]) for f in ("rows", "sampled", "tags")]
            == [targets, retained, truth],
            "Different cohort",
        )
    check(len(tags) == len(set(t["id"] for t in tags)) == 50, "Tag identities")
    check(all(t["day"] == t["tick"] // 86400 for t in tags), "Tag timing")
    check(sum(r["ambiguous"] for r in rows) == len(info["ambiguous"]) == 2, "Ambiguity")
    for r in rows:
        check(0 <= r["direct"] + r["pastOnly"] <= r["rows"], "Invalid flow counts")
        check(0 <= r["directTags"] + r["pastOnlyTags"] <= r["tags"], "Invalid tag coverage")
    results = {}
    for name, item in ledger["models"].items():
        scores = item["tag_scores"]
        rules = item["rules"]
        for rule in rules:
            if rule["capacity"] is not None:
                cap = rule["n"] // 1000
                check(
                    rule["capacity"] == cap
                    and rule["above"] < cap <= rule["above"] + rule["equal"],
                    "Calibration rank",
                )
                check(rule["inclusive"] == (rule["above"] + rule["equal"] <= cap), "Boundary tie")
            if rule["name"] == "census":
                check(
                    rule["n"] == VAL
                    and [rule["above"], rule["equal"]] == rule["restoredValidation"],
                    "Full validation population",
                )
            if rule["name"] in {"sample", "original"}:
                check(rule["n"] == 100052, "Sample cutoff")
            check(0 <= admitted(rule["restoredValidationTags"], rule) <= 52, "Validation hits")
        model = {}
        for group, days in item["cohorts"].items():
            validate_ranks(tags, scores, days, rules)
            for d in days:
                coverage = rows[d["day"]]
                n = {
                    "sample": coverage["sampled"],
                    "remote": coverage["remote"],
                    "census": coverage["rows"],
                    "unambiguous": coverage["rows"] - coverage["ambiguous"],
                }[group]
                check(d["rows"] == n, "Cohort size")
            model[group] = metrics(tags, scores, days, rules, expand_sample=group == "sample")
        full = model["census"]
        check(full["ap"] <= model["sample"]["ap"] + 1e-15, "Extra competitors improved AP")
        check(
            all(x <= y for x, y in zip(model["sample"]["ranks"], full["ranks"], strict=True)),
            "Adding unmatched rows improved rank",
        )
        for r in rules:
            key = r["name"]
            check(
                model["sample"]["rules"][key]["hits"] == full["rules"][key]["hits"],
                "Different tag decisions for same scores",
            )
        if "original" in item:
            original = item["original"]
            validate_ranks(tags, original["tags"], original["days"], rules[:1])
            model["original"] = metrics(
                tags, original["tags"], original["days"], rules[:1], expand_sample=True
            )
            check(model["original"]["rows"] == 250050, "Sample size")
            model["changedTags"] = sum(
                abs(a - b) > 1e-6 for a, b in zip(scores, original["tags"], strict=True)
            )
        model["omitDay"] = [
            metrics(tags, scores, item["cohorts"]["census"], rules, omit=d, include_details=False)[
                "ap"
            ]
            for d in range(21, 30)
        ]
        model["calibration"] = {
            r["name"]: dict(
                fullAlerts=admitted(r["restoredValidation"], r),
                fullHits=admitted(r["restoredValidationTags"], r),
            )
            for r in rules
        }
        results[name] = model
    check(len(results) == 15 and set(results) == set(info["inputs"]["names"]), "Detector inventory")
    check(full["rows"] == TEST, "Target population")
    check(results["source"]["census"]["rules"]["binary"]["hits"] == 50, "Source recurrence")
    check(results["current"]["census"]["rules"]["binary"]["hits"] == 50, "Current signature")
    return dict(
        coverage=[{k: v for k, v in x.items() if k != "hashes"} for x in rows],
        tags=tags,
        models=results,
        daysOmitted=list(range(21, 30)),
    )


def verify(out=None):
    out = out or HERE / "results"
    files = json.loads((out / "digests.json").read_bytes())
    for name, digest in files.items():
        check(sha(out / name) == digest, "Output changed: " + name)
    info = json.loads((out / "run.json").read_bytes())
    check(not info["inputs"]["pilot"], "Pilot data")
    for name, digest in info["inputs"]["code"].items():
        check(sha(HERE / name) == digest, "Source changed: " + name)
    check(sha(HERE / "PROTOCOL.md") == info["inputs"]["pins"]["PROTOCOL.md"], "Changed design")
    for key, v in info["models"].items():
        suffix = ".json" if key == "tree" else ".npz"
        check(files[key + suffix] == v["sha"], "Weight digest")
    ledger = json.loads(gzip.decompress((out / "rank_ledger.json.gz").read_bytes()))
    result = summarize(info, ledger)
    check(result == json.loads((out / "summary.json").read_bytes()), "Summary mismatch")
    with (HERE.parent / "atlas_joint" / "results" / "metrics.csv").open(
        encoding="utf-8", newline=""
    ) as f:
        for row in csv.DictReader(f):
            if row["split"] != "test":
                continue
            key = "thin-" + row["model"] + "-" + row["seed"]
            record = result["models"][key]["original"]
            check(abs(record["ap"] - float(row["average_precision"])) < 1e-12, "Paired AP")
            check(record["rules"]["original"]["hits"] == int(row["matches"]), "Paired hits")
            check(record["rules"]["original"]["alerts"] == int(row["alerts"]), "Paired workload")
    print("Verified 30 days, 215,755,807 LogOn rows, 15 scorers, tag ranks and all cutoffs.")
    return result


if __name__ == "__main__":
    verify()
