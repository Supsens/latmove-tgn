"""Independently recompute transfer metrics, calibration and paired workload changes."""

import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
PLAN = "7468b4fee25194686e9affbe918a193e05ba071bbefaf404dae6032a17cc7252"
PARITY = "d591341033cbfbad9da4f09519f8e196a236fde6f4d743e1ef0186081cd39ac3"
THIN_WEIGHTS = "7509f575f4c3b7a10ef1fe5649be08cef9cc9b2a2f59591217b9bc12bea77f07"
OUTPUTS = {"runs.csv", "paired.csv", "summary.json", "ledger.json.gz"}
PAIRS = [f"{kind}-{seed}" for kind in ("auth", "joint") for seed in (42, 43, 44)]
FITS = [f"{arm}-{key}" for arm in ("thin", "intact") for key in PAIRS]


def check(ok, detail):
    if not ok:
        raise ValueError("Inconsistent evidence in " + detail)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def is_digest(text):
    return isinstance(text, str) and len(text) == 64 and all(c in "0123456789abcdef" for c in text)


def load(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


def parity():
    check(sha(HERE / "design.json") == PLAN and sha(HERE / "parity.json") == PARITY, "dry run")
    design = load(HERE / "design.json")
    dry = load(HERE / "parity.json")
    check(dry["protocol"] == PLAN and dry["mode"] == "original-fit parity only", "mode")
    check(dry["sites"].keys() == design["sites"].keys(), "dry targets")
    for site, info in design["sites"].items():
        records = dry["sites"][site]
        check(list(records) == PAIRS, "original fits")
        for row in records.values():
            check(
                is_digest(row["scores_sha256"])
                and is_digest(row["ranks_sha256"])
                and 0 <= row["ap"] <= 1
                and 0 <= row["hits"] <= min(row["alerts"], info["tags"])
                and row["alerts"] <= info["events"],
                "dry score summary",
            )
    return design, dry["sites"]


def calibration(rule):
    check(set(rule) == {"n", "capacity", "above", "equal", "threshold", "inclusive"}, "rule schema")
    check(rule["n"] == 47686891 and rule["capacity"] == 47686, "validation denominator")
    a, b = rule["above"], rule["equal"]
    check(type(a) is int and type(b) is int and min(a, b) >= 0, "validation tie counts")
    check(0 <= rule["threshold"] <= 1 and a < 47686 <= a + b <= rule["n"], "calibration rank")
    check(rule["inclusive"] is (a + b == 47686), "strict or inclusive boundary")


def check_source(receipt, source):
    """Optional reconciliation against the released LANL digests and source rule ledger."""
    check(sha(source / "digests.json") == receipt["continuous"], "continuous release")
    inventory = load(source / "digests.json")
    for filename in [
        "run.json",
        "rank_ledger.json.gz",
        *(f"{f}.npz" for f in FITS if f.startswith("intact-")),
    ]:
        check(sha(source / filename) == inventory[filename], "continuous " + filename)
    identity = load(source / "run.json")
    check(identity["inputs"]["pilot"] is False, "pilot")
    rules = load(source / "rank_ledger.json.gz")["models"]
    for fit in FITS:
        expected = receipt["rules"][fit]
        chosen = [r for r in rules[fit]["rules"] if r["name"] == "census"]
        check(len(chosen) == 1 and {k: chosen[0][k] for k in expected} == expected, "census rule")
        check(
            chosen[0]["restoredValidation"] == [expected["above"], expected["equal"]],
            "census counts",
        )
        if fit.startswith("intact-"):
            check(
                inventory[fit + ".npz"]
                == receipt["weights"][fit]
                == identity["models"][fit]["sha"],
                "intact weight",
            )


def unpack(data, n):
    raw = base64.b64decode(data, validate=True)
    check(len(raw) == (n + 7) // 8, "packed length")
    bits = f"{int.from_bytes(raw, 'big'):0{8 * len(raw)}b}"
    check("1" not in bits[n:], "zero padding")
    return bits[:n]


def alert_bits(n, k):
    padding = -n % 8
    mask = ((1 << k) - 1) << (n - k + padding)
    return base64.b64encode(mask.to_bytes((n + 7) // 8, "big")).decode("ascii")


def metrics(site, name, proof, n, p, rule, original=None):
    rank = proof["rank"]
    check(
        is_digest(proof["scores_sha256"]) and set(rank) == {"labels", "ends", "flags"},
        "rank fields",
    )
    labels, ends, flags = (unpack(rank[k], n) for k in ("labels", "ends", "flags"))
    check(labels.count("1") == p and ends[-1] == "1" and 0 < p < n, "target counts")
    a, b = proof["above"], proof["equal"]
    check(
        type(a) is int and type(b) is int and min(a, b) >= 0 and a + b <= n, "test threshold counts"
    )
    check(a == 0 or ends[a - 1] == "1", "threshold splits a tier")
    if b:
        check(ends.find("1", a) == a + b - 1, "boundary tie size")
    k = a + (b if rule["inclusive"] else 0)
    check(flags == "1" * k + "0" * (n - k), "alert operator or split tie")
    hits = labels.count("1", 0, k)
    # Each tagged observation contributes precision at its own inclusive rank, and
    # two points per lower-scoring reference plus one per tied reference to AUC.
    contributions = []
    pairs = 0
    tag = labels.find("1")
    seen = 0
    while tag != -1:
        first = ends.rfind("1", 0, tag) + 1
        last = ends.index("1", tag) + 1
        count = labels.count("1", tag, last)
        seen += count
        contributions.append(count * seen / last)
        below = n - p - (last - seen)
        pairs += count * (2 * below + last - first - count)
        tag = labels.find("1", last)
    ap = math.fsum(contributions) / p
    if original is not None:
        check(proof["scores_sha256"] == original["scores_sha256"], "thin score digest")
        check(math.isclose(ap, original["ap"], rel_tol=1e-12, abs_tol=1e-15), "thin AP")
        old = dict(rank, flags=alert_bits(n, original["alerts"]))
        check(canonical(old) == original["ranks_sha256"], "original ranking and tiers")
    return dict(
        site=site,
        fit=name,
        events=n,
        tags=p,
        threshold=rule["threshold"],
        operator=">=" if rule["inclusive"] else ">",
        ap=ap,
        auc=pairs / (2 * p * (n - p)),
        recall=hits / p,
        f1=2 * hits / (k + p),
        unmatched_rate=(k - hits) / (n - p),
        alerts=k,
        hits=hits,
        unmatched=k - hits,
        misses=p - hits,
    )


def contrast(site, name, table, thin, intact):
    check(len(table) == 8 and all(type(x) is int and x >= 0 for x in table), "paired table")
    for label in (0, 1):
        cells = table[4 * label : 4 * label + 4]
        events = thin["tags"] if label else thin["events"] - thin["tags"]
        field = "hits" if label else "unmatched"
        check(sum(cells) == events and sum(cells[2:]) == thin[field], "thin paired margin")
        check(cells[1] + cells[3] == intact[field], "intact paired margin")
    return dict(
        site=site,
        pair=name,
        ap_delta=intact["ap"] - thin["ap"],
        auc_delta=intact["auc"] - thin["auc"],
        gained_hits=table[5],
        lost_hits=table[6],
        gained_unmatched=table[1],
        lost_unmatched=table[2],
    )


def compare(observed, expected, what):
    check(observed.keys() == expected.keys(), what + " fields")
    for key, x in expected.items():
        v = observed[key]
        if isinstance(x, dict):
            compare(v, x, what + " " + key)
        elif isinstance(x, float):
            check(math.isclose(float(v), x, rel_tol=1e-12, abs_tol=1e-15), what + " " + key)
        else:
            check(str(v) == str(x), what + " " + key)


def summary(rows, variant):
    keys = [k for k in PAIRS if k.startswith(variant + "-")]
    changes = [rows["intact-" + k]["ap"] - rows["thin-" + k]["ap"] for k in keys]
    result = dict(
        delta_ap=mean(changes),
        min_delta=min(changes),
        max_delta=max(changes),
        higher=sum(x > 0 for x in changes),
        lower=sum(x < 0 for x in changes),
        equal=changes.count(0.0),
    )
    for arm in ("thin", "intact"):
        result[arm] = {
            field: mean(rows[arm + "-" + k][field] for k in keys)
            for field in (
                "ap",
                "auc",
                "recall",
                "f1",
                "unmatched_rate",
                "alerts",
                "hits",
                "unmatched",
                "misses",
            )
        }
    return result


def table(path, column):
    out = {}
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            key = row["site"], row[column]
            check(key not in out, "duplicate record")
            out[key] = row
    return out


def verify(folder=HERE / "results", source=None):
    design, dry = parity()
    receipt = load(folder / "receipt.json")
    check(receipt["protocol"] == PLAN and receipt["parity"] == PARITY, "study pins")
    check(
        set(receipt["outputs"]) == OUTPUTS and is_digest(receipt["continuous"]), "release inventory"
    )
    for name, digest in receipt["outputs"].items():
        check(sha(folder / name) == digest, name)
    rules = receipt["rules"]
    hashes = receipt["weights"]
    check(set(rules) == set(hashes) == set(FITS), "fit inventory")
    check(all(is_digest(v) for v in hashes.values()), "weight digests")
    check(
        canonical({k: v for k, v in hashes.items() if k.startswith("thin-")}) == THIN_WEIGHTS,
        "thin weights",
    )
    for rule in rules.values():
        calibration(rule)
    if source is not None:
        check_source(receipt, source)
    ledger = load(folder / "ledger.json.gz")
    report = load(folder / "summary.json")
    check(ledger.keys() == report.keys() == design["sites"].keys(), "site inventory")
    runs = table(folder / "runs.csv", "fit")
    paired = table(folder / "paired.csv", "pair")
    for site, info in design["sites"].items():
        data = ledger[site]
        check(set(data["fits"]) == set(FITS) and set(data["paired"]) == set(PAIRS), "site models")
        rows = {}
        for fit in FITS:
            original = dry[site][fit[5:]] if fit.startswith("thin-") else None
            rows[fit] = metrics(
                site, fit, data["fits"][fit], info["events"], info["tags"], rules[fit], original
            )
            compare(runs.pop((site, fit)), rows[fit], "run")
        for key in PAIRS:
            values = contrast(
                site, key, data["paired"][key], rows["thin-" + key], rows["intact-" + key]
            )
            compare(paired.pop((site, key)), values, "comparison")
        compare(report[site], {v: summary(rows, v) for v in design["variants"]}, "summary")
    check(not runs and not paired, "extra results")
    return 36, 18


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "results")
    parser.add_argument("--continuous", type=Path)
    parser.add_argument("--parity", action="store_true")
    args = parser.parse_args()
    if args.parity:
        parity()
        print("Checked the pinned original-fit dry run on 3 sites and 18 fit-site pairs.")
    else:
        runs, pairs = verify(args.folder, args.continuous)
        print(f"Verified {runs} external metrics and {pairs} paired comparisons.")
