"""Reconstruct AP and alert counts for paired schedules. Standard library only."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import itertools
import json
from pathlib import Path
from statistics import mean

HERE = Path(__file__).resolve().parent
DESIGN = "6a35bf51d6400a3f3fc7f96da774002453a7fe34544e664397ef9af83e208a50"
BRANCHES = ("blind", "retained")
SEEDS = (42, 43, 44)
FITS = ("frozen", *BRANCHES)
CUTS = {42: 0.7447295784950256, 43: 0.5411739945411682, 44: 0.6024258136749268}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def digest(s):
    return len(s) == 64 and bytes.fromhex(s) != bytes(32)


def admit(p, rule):
    return p > rule["threshold"] or (rule["inclusive"] and p == rule["threshold"])


def summarize(block, name, rule):
    total, n = (100052, 52) if name == "validation" else (250050, 50)
    scores = block["tagged"]
    check(len(scores) == n and block["rows"] == total, "Scoring universe")
    check(digest(block["scores"]), "Score hash")
    above, same = block["cut"][0]
    check(min(above, same) >= 0 and above + same <= total, "Invalid threshold counts")
    if name == "validation":
        check((above, same) == (rule["above"], rule["equal"]), "Cutoff reconstruction")
    alerts = above + (same if rule["inclusive"] else 0)
    found = sum(admit(s, rule) for s in scores)
    counts = {}
    for x, a, b in zip(scores, block["above"], block["equal"], strict=True):
        check(0 <= x <= 1 and 0 <= a < a + b <= total and b >= scores.count(x), "Invalid tie")
        check(counts.setdefault(x, (a, b)) == (a, b), "Changed rank in tie")
        check(a + b <= alerts if admit(x, rule) else a >= alerts, "Threshold versus rank")
    last_rank = 0
    for _, (a, b) in sorted(counts.items(), reverse=True):
        check(a >= last_rank, "Inverted rank counts")
        last_rank = a + b
    ap = mean(sum(y >= x for y in scores) / sum(counts[x]) for x in scores)
    check(abs(ap - block["crosscheck"]) < 1e-12, "AP reference")
    return dict(
        ap=ap,
        hits=found,
        alerts=alerts,
        unmatched=alerts - found,
        f1=2 * found / (alerts + n),
        fpr=(alerts - found) / (total - n),
    )


def tables(records):
    rows = []
    probes = []
    check([r["draw"] for r in records] == list(range(1, 13)), "Draw schedule")
    inventory = records[0]["inputs"]["inventory"]
    check(
        all(digest(inventory[k]) for k in ("writerUnion", "ids", "targets", "encoding")),
        "Missing writer inputs",
    )
    check(
        inventory["census"] == "eee54f2ee202756f25e403b7b896ec1d4c6152f1ab65fc1b5beb3a3187faf53d",
        "Different LANL data",
    )
    check(450700 <= inventory["records"] <= 450700 * 13, "Invalid union")
    seen = set()
    same_model = {}
    for record in records:
        draw = record["draw"]
        check(record["inputs"] == records[0]["inputs"], "Input drift")
        for split, p in [("train", 598), ("validation", 52), ("test", 50)]:
            item = record["selection"][split]
            check(0 <= item["hits"] <= p and item["hits"] + item["replaced"] == p, "Mask pairing")
            for k in BRANCHES:
                key = item[k]
                check(
                    digest(key) and (item["replaced"] == 0 or key not in seen), "Repeated schedule"
                )
                seen.add(key)
        for k in BRANCHES:
            occupancy = record["occupancy"][k]
            check(occupancy["checked"] >= 700, "Missing historical checks")
            for cohort, n in [("tagged", 50), ("unmatched", 250000)]:
                for endpoint in ["source", "destination"]:
                    values = occupancy[cohort][endpoint]
                    check(
                        0 <= values["withTag"] <= n
                        and values["withTag"]
                        <= values["earlierTagged"]
                        <= min(4 * values["withTag"], values["filled"])
                        <= 4 * n,
                        "Message counts",
                    )
                    check(0 <= values["filled"] <= 4 * n, "Occupancy")
                    check(
                        (values["age"] is None and values["filled"] == 0)
                        or (values["filled"] > 0 and values["age"] > 0),
                        "Age",
                    )
                    probes.append(
                        dict(draw=draw, writing=k, cohort=cohort, endpoint=endpoint, **values)
                    )
        expected = set(itertools.product(FITS, BRANCHES, SEEDS))
        for cell in record["runs"]:
            fit, evaluation, seed = cell["fit"], cell["evaluation"], cell["seed"]
            expected.remove((fit, evaluation, seed))
            training = (0 if fit == "frozen" else draw, fit, seed)
            fingerprint = (cell["sha"], cell["loss"])
            check(
                digest(cell["sha"]) and same_model.setdefault(training, fingerprint) == fingerprint,
                "Weights changed",
            )
            rule = cell["rule"]
            check(rule["n"] == 100052, "Calibration population")
            if fit == "frozen":
                check(
                    rule["threshold"] == CUTS[seed]
                    and rule["inclusive"]
                    and rule["capacity"] is None
                    and not cell["loss"],
                    "Frozen rule",
                )
            else:
                cap = int(rule["capacity"])
                check(
                    cap == 100 and len(cell["loss"]) == 8 and all(v > 0 for v in cell["loss"]),
                    "Fit",
                )
                check(rule["above"] < cap <= rule["above"] + rule["equal"], "Budget rank")
                check(rule["inclusive"] == (rule["above"] + rule["equal"] <= cap), "Validation tie")
            v = summarize(cell["validation"], "validation", rule)
            t = summarize(cell["test"], "test", rule)
            rows.append(
                dict(
                    draw=draw,
                    seed=seed,
                    training=fit,
                    history=evaluation,
                    cutoff=rule["threshold"],
                    inclusive=rule["inclusive"],
                    validation_hits=v["hits"],
                    validation_alerts=v["alerts"],
                    **t,
                )
            )
        check(not expected, "Missing arm")
    pairs = []
    for training in FITS:
        for draw in range(1, 13):
            arm = [r for r in rows if r["draw"] == draw and r["training"] == training]
            summary = dict(training=training, draw=draw)
            for field in ("ap", "hits", "unmatched", "f1", "fpr"):
                v = {h: mean(r[field] for r in arm if r["history"] == h) for h in BRANCHES}
                summary[field + "_blind"] = v["blind"]
                summary[field + "_retained"] = v["retained"]
                summary[field + "_difference"] = v["retained"] - v["blind"]
            pairs.append(summary)
    combined = []
    for fit in FITS:
        arm = [p for p in pairs if p["training"] == fit]
        d = [p["ap_difference"] for p in arm]
        combined.append(
            dict(
                training=fit,
                **{k: mean(p[k] for p in arm) for k in arm[0] if k not in ("training", "draw")},
                minimum=min(d),
                maximum=max(d),
                positive=sum(x > 0 for x in d),
            )
        )
    return {"runs": rows, "paired": pairs, "occupancy": probes, "summary": combined}


def csv_bytes(rows):
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: f"{v:.13g}" if isinstance(v, float) else v for k, v in row.items()})
    return buf.getvalue().encode()


def verify(out, scratch=None):
    check(sha(HERE / "PROTOCOL.md") == DESIGN, "Changed protocol")
    if scratch:
        data = [json.loads((scratch / f"draw{i:02d}.json").read_bytes()) for i in range(1, 13)]
        out.mkdir(parents=True, exist_ok=False)
        ledger = json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
        (out / "ledger.json.gz").write_bytes(gzip.compress(ledger, mtime=0))
    raw = (out / "ledger.json.gz").read_bytes()
    records = json.loads(gzip.decompress(raw))
    for name, fingerprint in records[0]["inputs"]["code"].items():
        check(sha(HERE.parent / name) == fingerprint, "Changed source " + name)
    summary = tables(records)
    digests = {"ledger.json.gz": hashlib.sha256(raw).hexdigest()}
    for name, rows in summary.items():
        path = out / (name + ".csv")
        expected = csv_bytes(rows)
        if scratch:
            path.write_bytes(expected)
        check(path.read_bytes() == expected, "Table mismatch " + name)
        digests[path.name] = sha(path)
    target = out / "digests.json"
    if scratch:
        target.write_bytes((json.dumps(digests, sort_keys=True, indent=2) + "\n").encode())
    check(json.loads(target.read_bytes()) == digests, "Altered evidence")
    print("Verified 12 paired histories, 72 refits and 216 paired evaluation cells.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=HERE / "results")
    p.add_argument("--from-scratch", type=Path)
    args = p.parse_args()
    verify(args.out, args.from_scratch)
