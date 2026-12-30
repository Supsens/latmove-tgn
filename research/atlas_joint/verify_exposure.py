"""Audit coverage arithmetic, exposed-row decisions and average precision with only Python."""

import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent


def ap(rows):
    seen = 0
    value = 0
    for end, hits in rows:
        seen += hits
        assert end >= seen and hits > 0
        value += hits * seen / end
    assert seen == 50
    return value / seen


def summarize(ledger, receipt):
    rows = []
    for key, (before, after) in ledger["pairs"].items():
        assert len(before) == len(after) == len(ledger["ids"])
        rule = receipt["models"][key]["rule"]
        assert rule["threshold_semantics"] == "inclusive"
        cut = rule["threshold"]
        pairs = list(zip(before, after, strict=True))
        assert all(0 <= x <= 1 and 0 <= y <= 1 for x, y in pairs)
        ranks = ledger["ranks"][key]
        rows.append(
            dict(
                model=key,
                originalAP=ap(ranks[0]),
                maskedAP=ap(ranks[1]),
                removed=sum(x >= cut > y for x, y in pairs),
                added=sum(y >= cut > x for x, y in pairs),
                changed=sum(x != y for x, y in pairs),
                maxDelta=max(abs(x - y) for x, y in pairs),
            )
        )
    return rows


def verify():
    src = HERE / "exposure"
    data = json.loads((src / "coverage.json").read_bytes())
    raw = (src / "exposed.json.gz").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == data["sha"]
    ledger = json.loads(gzip.decompress(raw))
    receipt = json.loads((HERE / "results/receipt.json").read_bytes())
    assert summarize(ledger, receipt) == data["summary"]
    with (HERE / "results/metrics.csv").open(encoding="utf-8", newline="") as file:
        scores = {
            r["model"] + "-" + r["seed"]: float(r["average_precision"])
            for r in csv.DictReader(file)
            if r["split"] == "test"
        }
    assert len(data["summary"]) == 3
    for r in data["summary"]:
        assert math.isclose(r["originalAP"], scores[r["model"]], abs_tol=1e-12)
    assert len(ledger["ids"]) == len(set(ledger["ids"])) == 8714
    for split, expected in [
        ("train", [100598, 598, 6038, 50]),
        ("validation", [100052, 52, 2611, 1]),
        ("test", [250050, 50, 1477, 0]),
    ]:
        days = [r for r in data["coverage"] if r["split"] == split]
        assert len({r["day"] for r in days}) == len(days)
        totals = [
            sum(row[k] for row in days)
            for k in ["rows", "tags", "direct", "directTags", "historyOnly", "historyOnlyTags"]
        ]
        assert totals[:4] == expected
        if split == "test":
            assert totals[4:] == [7237, 0]
        print(split, totals)
    print("Verified flow coverage and paired scores at fixed cutoffs.")


if __name__ == "__main__":
    verify()
