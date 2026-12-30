"""Recompute all 24 scorecards from de-identified rank bitmaps with standard Python."""

import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent


def check(ok, field):
    if not ok:
        raise ValueError(f"Mismatch in {field}")


def measures(ledger, n, positives):
    def unpack(key):
        raw = base64.b64decode(ledger[key], validate=True)
        check(len(raw) == (n + 7) // 8, "bitmap length")
        padded = "".join(f"{b:08b}" for b in raw)
        check("1" not in padded[n:], "padding")
        return padded[:n]

    y, ends, flags = map(unpack, ("labels", "ends", "flags"))
    check(y.count("1") == positives and ends[-1] == "1", "labels")
    alerts = flags.count("1")
    check("01" not in flags and (not alerts or ends[alerts - 1] == "1"), "score cutoff split a tie")
    tp = y[:alerts].count("1")
    fp, fn = alerts - tp, positives - tp
    # Each tag contributes precision at the end of the score group containing it.
    positions = []
    total = group = 0
    for i, (label, end) in enumerate(zip(y, ends, strict=True), 1):
        if label == "1":
            total += 1
            group += 1
        if group and end == "1":
            positions.append(total * group / i)
            group = 0
    return dict(
        tp=tp,
        fp=fp,
        tn=n - positives - fp,
        fn=fn,
        alerts=alerts,
        fpr=fp / (n - positives),
        recall=tp / positives,
        f1=2 * tp / (2 * tp + fp + fn),
        ap=math.fsum(positions) / positives,
    )


def verify(folder=HERE):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    for name, digest in receipt["outputs"].items():
        check(hashlib.sha256((folder / name).read_bytes()).hexdigest() == digest, name)
    data = json.loads((folder / "transfer.json").read_bytes())
    ledger = json.loads(gzip.decompress((folder / "ranks.json.gz").read_bytes()))
    with (folder / "runs.csv").open(encoding="utf8", newline="") as stream:
        csv_rows = {f"{r['site']}-{r['model']}-{r['seed']}": r for r in csv.DictReader(stream)}
    check(len(ledger) == len(csv_rows) == 24, "run count")
    thresholds = {}
    for site in data["sites"]:
        for model in site["models"]:
            runs = model["runs"]
            check([r["seed"] for r in runs] == data["seeds"], "paired seeds")
            for row in runs:
                detector = f"{model['id']}-{row['seed']}"
                name = f"{site['id']}-{detector}"
                rule = (row["operator"], row["threshold"])
                check(rule == thresholds.setdefault(detector, rule), "frozen cutoff")
                check(
                    rule == (csv_rows[name]["operator"], float(csv_rows[name]["threshold"])), "rule"
                )
                values = measures(ledger[name], site["events"], site["positives"])
                for k, value in values.items():
                    check(math.isclose(value, row[k], rel_tol=1e-12), "viewer " + k)
                    check(
                        math.isclose(value, float(csv_rows[name][k]), rel_tol=1e-12), "table " + k
                    )
            for k in values:
                sample = [r[k] for r in runs]
                check(
                    (mean(sample), min(sample), max(sample))
                    == (model[k], model[k + "Min"], model[k + "Max"]),
                    "seed summary",
                )
    with (folder / "group_coverage.csv").open(encoding="utf8", newline="") as stream:
        groups = list(csv.DictReader(stream))
    check(len(groups) == 6, "group panels")
    for row in groups:
        record = csv_rows[f"synthetic-{row['model']}-{row['seed']}"]
        check(int(row["tagged_self_loops"]) + int(row["tagged_directed"]) == 42300, "tag inventory")
        check(
            int(row["directed_hits"]) + int(row["self_loop_hits"]) == int(record["tp"]), "hit types"
        )
        check(int(row["test_alerts"]) == int(record["alerts"]), "group queue")
        check(
            int(row["all_members_alerted"])
            <= int(row["first_edge_alerted"])
            <= int(row["any_edge_alerted"])
            <= int(row["directed_hits"]),
            "member counts",
        )
    return len(csv_rows)


if __name__ == "__main__":
    print(f"Verified {verify()} frozen scorecards, seed summaries and group totals.")
