"""Recompute the fourteen-file follow-up from the de-identified ledger, offline."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
from bisect import bisect_left, bisect_right
from collections import Counter
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
LOCK = "989b27559c4967710a0c1c3e2eae74692f4e242633302dbdc80099e8e74854c6"
OUTPUTS = {"files.csv", "cohorts.csv", "counts.csv", "runs.csv", "scores.csv.gz", "summary.json"}
RULES = {
    "auth-42": 0.7447295784950256,
    "auth-43": 0.5411739945411682,
    "auth-44": 0.6024258136749268,
    "joint-42": 0.717845618724823,
    "joint-43": 0.5119993090629578,
    "joint-44": 0.6040828227996826,
}
# Previously published ten-file AP and frozen alert counts from ../atlas_public/runs.csv.
OLDER = {
    "auth-42": (0.0072080740688039635, 235),
    "auth-43": (0.0075241810970984695, 244),
    "auth-44": (0.007250714887624993, 278),
    "joint-42": (0.007240695395111162, 238),
    "joint-43": (0.007510105377596642, 217),
    "joint-44": (0.007298397524080031, 276),
}


def check(ok, detail):
    if not ok:
        raise ValueError(f"Evidence mismatch in {detail}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(folder, name):
    data = (folder / name).read_bytes()
    if name.endswith(".gz"):
        data = gzip.decompress(data)
    return list(csv.DictReader(io.StringIO(data.decode("utf-8"))))


def compare(row, expected, field):
    check(row.keys() == expected.keys(), field + " fields")
    for key, value in expected.items():
        if value is None:
            ok = row[key] in ("", None)
        elif isinstance(value, float):
            ok = math.isclose(float(row[key]), value, rel_tol=1e-12, abs_tol=1e-15)
        else:
            ok = str(row[key]) == str(value)
        check(ok, field + " " + key)


def metrics(observations, threshold):
    positives = sorted(s for y, s in observations if y)
    reference = sorted(s for y, s in observations if not y)
    p, q = len(positives), len(reference)
    hits = p - bisect_left(positives, threshold)
    unmatched = q - bisect_left(reference, threshold)
    ap = auc = first = last = None
    if p:
        best = positives[-1]
        first = 1 + q - bisect_right(reference, best)
        last = p + q - bisect_left(positives, best) - bisect_left(reference, best)
    if p and q:
        precision = []
        pairs = 0
        for score in positives:
            at_least = p - bisect_left(positives, score)
            below = bisect_left(reference, score)
            precision.append(at_least / (at_least + q - below))
            pairs += below + bisect_right(reference, score)
        ap = mean(precision)
        auc = pairs / (2 * p * q)
    return dict(
        events=p + q,
        tags=p,
        ap=ap,
        auc=auc,
        alerts=hits + unmatched,
        hits=hits,
        unmatched=unmatched,
        misses=p - hits,
        best_first=first,
        best_last=last,
    )


def scope_names(cohort, evidence, success):
    names = {"all", cohort, cohort.split("-")[0], evidence}
    names.add("added_4" if cohort in {"Windows-09", "Windows-10", "Windows-11"} else "previous_10")
    if evidence != "local":
        names.add("unequal_tokens")
    if evidence == "explicit_distinct":
        names.add("explicit_distinct_success" if success else "explicit_distinct_failure")
    return names


def read_ledger(folder, design):
    data = read(folder, "scores.csv.gz")
    expected = ["count", "cohort", "scope", "from_address", "success", "label", *RULES]
    check(data and list(data[0]) == expected, "score fields")
    observations = []
    counts = Counter()
    tags = Counter()
    addresses = Counter()
    for row in data:
        cohort = row["cohort"]
        scope = row["scope"]
        check(
            cohort in design["cohorts"] and scope in ("local", "explicit_distinct", "unresolved"),
            "scope",
        )
        check(
            row["success"] in ("True", "False") and row["from_address"] in ("True", "False"),
            "types",
        )
        success = row["success"] == "True"
        address = row["from_address"] == "True"
        check(scope == "local" or address == (scope == "explicit_distinct"), "resolution")
        check(not cohort.startswith("SSH") or address, "SSH token")
        n, y = int(row["count"]), int(row["label"])
        check(n > 0 and y in (0, 1), "row frequency")
        scores = {key: float(row[key]) for key in RULES}
        check(all(0 <= s <= 1 for s in scores.values()), "score range")
        key = (cohort, scope, success)
        counts[key] += n
        tags[key] += n * y
        addresses[cohort] += n * address
        observations.extend([(scope_names(cohort, scope, success), y, scores)] * n)
    reported = read(folder, "counts.csv")
    check(len(reported) == len(counts), "count groups")
    for actual, key in zip(reported, sorted(counts), strict=True):
        cohort, scope, success = key
        compare(
            actual,
            dict(cohort=cohort, scope=scope, success=success, events=counts[key], tags=tags[key]),
            "endpoint counts",
        )
    return observations, addresses


def intake(folder, sources, design, observations, addresses):
    files = read(folder, "files.csv")
    cohorts = read(folder, "cohorts.csv")
    check(len(files) == len(sources) == 14 and len(cohorts) == 12, "host inventory")
    for file, source in zip(files, sources, strict=True):
        check(
            file["cohort"] == source["cohort"] and int(file["part"]) == source["part"],
            "source alignment",
        )
        numbers = {k: int(v) for k, v in file.items() if k != "cohort"}
        check(min(numbers.values()) >= 0, "nonnegative counts")
        reasons = [
            "not_candidate",
            "malformed",
            "stage_missing",
            "stage_conflict",
            "no_endpoint",
            "eligible",
        ]
        check(
            sum(numbers[k] for k in reasons) == source["csv_records"] == numbers["records"],
            "input conservation",
        )
        check(
            numbers["tags"] <= numbers["eligible"]
            and numbers["excluded_tags"] <= numbers["no_endpoint"],
            "input tags",
        )
        check(numbers["from_address"] <= numbers["eligible"], "source count")
        forms = sum(numbers[k] for k in ("inline", "trailing", "both"))
        check(
            numbers["eligible"] + numbers["no_endpoint"]
            <= forms
            <= numbers["records"] - numbers["not_candidate"],
            "label forms",
        )
        if source["source"] == "windows":
            original = source["windows_login_id_counts"]
            check(
                sum(original.values()) == numbers["records"] - numbers["not_candidate"],
                "Windows candidates",
            )
            check(
                numbers["missing_4624"] + numbers["missing_4625"] == numbers["stage_missing"],
                "missing stages",
            )
            check(
                all(numbers["missing_" + k] <= n for k, n in original.items()), "Windows exclusions"
            )
    for cohort, name in zip(cohorts, design["cohorts"], strict=True):
        parts = [f for f in files if f["cohort"] == name]
        check(cohort["cohort"] == name and int(cohort["files"]) == len(parts), "cohort files")
        total = {k: int(v) for k, v in cohort.items() if k != "cohort"}
        check(
            min(total.values()) >= 0 and total["distinct_seconds"] <= total["events"],
            "cohort counts",
        )
        for before, after, suffix in (
            ("eligible", "events", "rows"),
            ("tags", "tags", "tags"),
            ("from_address", "from_address", "addresses"),
        ):
            gross = sum(int(part[before]) for part in parts)
            check(
                gross == total[after] + total["duplicate_" + suffix] + total["conflict_" + suffix],
                "overlap " + suffix,
            )
        check(total["conflict_rows"] == 2 * total["conflict_keys"], "two-export conflicts")
        check(
            sum(int(part["no_endpoint"]) for part in parts)
            == total["missing_events"]
            + total["missing_duplicates"]
            + total["missing_conflict_rows"],
            "overlap of excluded observations",
        )
        check(
            sum(int(part["excluded_tags"]) for part in parts)
            == total["missing_tags"]
            + total["missing_duplicate_tags"]
            + total["missing_conflict_tags"]
            and total["missing_success_tags"] <= total["missing_tags"] <= total["missing_events"],
            "excluded positive tags",
        )
        rows = [label for scopes, label, _ in observations if name in scopes]
        check(
            len(rows) == total["events"]
            and sum(rows) == total["tags"]
            and addresses[name] == total["from_address"],
            "cohort ledger",
        )


def verify(folder=HERE / "results"):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    design_bytes = (HERE / "design.json").read_bytes()
    check(sha(design_bytes) == LOCK == receipt["protocol"], "design")
    design = json.loads(design_bytes)
    inventory = (HERE / "sources.json").read_bytes()
    check(sha(inventory) == design["sources"] == receipt["sources"], "publisher pins")
    check(set(receipt["outputs"]) == OUTPUTS and list(RULES) == design["fits"], "receipt")
    for name, value in receipt["outputs"].items():
        check(sha((folder / name).read_bytes()) == value, name)
    observations, addresses = read_ledger(folder, design)
    intake(folder, json.loads(inventory)["files"], design, observations, addresses)
    rows = read(folder, "runs.csv")
    table = {(row["scope"], row["fit"]): row for row in rows}
    panels = json.loads((folder / "summary.json").read_bytes())
    check([s["scope"] for s in panels] == design["panels"] + design["cohorts"], "panels")
    check(len(table) == len(rows) == len(panels) * len(RULES), "paired results")
    for panel in panels:
        name = panel["scope"]
        members = [(y, scores) for scopes, y, scores in observations if name in scopes]
        check(
            len(members) == panel["events"] and sum(y for y, _ in members) == panel["tags"],
            "panel count",
        )
        computed = {}
        for row, (fit, threshold) in zip(panel["fits"], RULES.items(), strict=True):
            values = metrics([(y, scores[fit]) for y, scores in members], threshold)
            compare(row, dict(fit=fit, **values), "summary fit")
            compare(
                table[name, fit],
                dict(scope=name, fit=fit, threshold=threshold, **values),
                "fit table",
            )
            if name == "previous_10":
                ap, alerts = OLDER[fit]
                check(
                    (values["events"], values["tags"], values["alerts"], values["hits"])
                    == (1992, 27, alerts, 0)
                    and math.isclose(ap, values["ap"], rel_tol=1e-12),
                    "old ten-file results",
                )
            computed[fit] = values
        for variant in ("auth", "joint"):
            fits = [v for k, v in computed.items() if k.startswith(variant + "-")]
            summary = {}
            for field in ("ap", "auc", "alerts", "hits", "unmatched", "misses"):
                values = [r[field] for r in fits]
                summary[field] = None if None in values else mean(values)
            compare(panel[variant], summary, "three-fit mean")
    return len(rows), len(observations)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    runs, events = verify(parser.parse_args().folder)
    print(f"Verified {runs} results on {events:,} events from 14 files and 12 capture hosts.")
