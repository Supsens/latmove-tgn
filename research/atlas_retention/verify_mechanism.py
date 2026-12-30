"""Replay the age crossings independently with Python arithmetic and the frozen weights."""

import argparse
import ast
import base64
import csv
import gzip
import hashlib
import io
import json
import math
import struct
from functools import cache
from pathlib import Path
from statistics import mean
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PINS = {
    "42": ("d683c9bb45d0b90e02bd83bbc2eff45a303b97b88fa1ff41047e646d3d99f24c", 0.7447295784950256),
    "43": ("b5ac8e9abba2853a35848e747b063e56ac05c028777725020316141469a4be89", 0.5411739945411682),
    "44": ("5fb490492f032877edc99cf73bc15f03d6a7c577e5c22a120c0ead55758e4625", 0.6024258136749268),
}
ENDPOINTS = {"source": {0}, "destination": {1}, "both": {0, 1}}
CORNERS = ("full", "age_only", "other_only", "omit")
START = 200650


def check(value, msg):
    if not value:
        raise ValueError(f"Age contrast mismatch in {msg}")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def array(raw):
    check(raw[:8] == b"\x93NUMPY\x01\x00", "array version")
    end = 10 + int.from_bytes(raw[8:10], "little")
    header = ast.literal_eval(raw[10:end].decode("ascii"))
    check(not header["fortran_order"] and header["descr"] == "<f4", "array type")
    shape = header["shape"]
    flat = struct.unpack(f"<{math.prod(shape)}f", raw[end:])
    return (
        flat if len(shape) == 1 else [flat[i : i + shape[1]] for i in range(0, len(flat), shape[1])]
    )


def current(fields):
    auth, logon, failed, loop = fields
    check(0 <= auth < 14 and 0 <= logon < 11 and failed in (0, 1) and loop in (0, 1), "categories")
    x = [0] * 31
    x[auth] = x[14 + logon] = 1
    x[25:27] = [failed, loop]
    return x


def model(encoded, pin):
    raw = base64.b64decode(encoded, validate=True)
    check(sha(raw) == pin, "checkpoint")
    with ZipFile(io.BytesIO(raw)) as archive:
        weights = {k[:-4]: array(archive.read(k)) for k in archive.namelist()}

    def layer(x, name):
        matrix, biases = weights[name + ".weight"], weights[name + ".bias"]
        out = [
            b + math.fsum(a * v for a, v in zip(row, x, strict=True))
            for row, b in zip(matrix, biases, strict=True)
        ]
        return out if name == "head.2" else [max(v, 0) for v in out]

    @cache
    def message(role, age, fields):
        t = math.log1p(age) / math.log1p(86400)
        t = struct.unpack("<f", struct.pack("<f", t))[0]
        features = [*current(fields), role, t]
        return layer(layer(features, "message.0"), "message.2")

    def forward(query, swap, omit_context, use_omit_age):
        base = query["omit" if omit_context else "full"]
        donor = query["omit" if use_omit_age else "full"]
        x = current(query["current"])
        for side, entries in enumerate(base):
            total = [0.0] * 32
            for slot, (_, role, age, *fields) in enumerate(entries):
                if side in swap and slot < len(donor[side]):
                    age = donor[side][slot][2]
                for i, value in enumerate(message(role, age, tuple(fields))):
                    total[i] += value
            x.extend(v / 4 for v in total)
        logit = layer(layer(x, "head.0"), "head.2")[0]
        return logit, 1 / (1 + math.exp(-logit))

    return forward


def check_queries(queries, primary):
    raw = base64.b64decode(primary["labels"], validate=True)
    tags = {i for i in range(450700) if raw[i // 8] & (128 >> (i % 8))}
    check(
        [q["target"] + START for q in queries] == sorted(i for i in tags if i >= START), "tag order"
    )
    for q in queries:
        check(q["current"] == [13, 5, 0, 0], "current observation")
        key = str(q["target"])
        for arm in ("full", "omit"):
            check(len(q[arm]) == 2, "endpoint count")
            for side, records in enumerate(q[arm]):
                check(len(records) == 4, "observed occupied slots")
                if key in primary["queries"]:
                    candidates = primary["queries"][key][side]
                    selected = [
                        p for p in candidates if arm == "full" or p < START or p not in tags
                    ][:4]
                    check([rec[0] for rec in records] == selected[::-1], "retained messages")
                else:
                    check(q["full"] == q["omit"], "unchanged history")
                for prior, role, age, *fields in records:
                    check(
                        0 <= prior < q["target"] + START and age > 0 and role in (-1, 0, 1), "prior"
                    )
                    check((role == 0) == bool(fields[-1]), "loop role")
                    if prior in tags:
                        check(primary["ages"][key][str(prior)] == age, "prior tag age")
                        check(fields == [13, 5, 0, 0], "prior tag fields")


def numbers(row):
    return {k: float(v) for k, v in row.items() if k not in ("seed", "scope", "tag")}


def verify(folder=HERE / "mechanism", primary_folder=HERE / "results"):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    check(set(receipt["outputs"]) == {"inputs.json.gz", "contrasts.csv", "summary.csv"}, "outputs")
    for name, expected in receipt["outputs"].items():
        check(sha((folder / name).read_bytes()) == expected, name)
    ledger = (primary_folder / "ledger.json.gz").read_bytes()
    check(sha(ledger) == receipt["primary_ledger"], "primary score ledger")
    primary = json.loads(gzip.decompress(ledger))
    data = json.loads(gzip.decompress((folder / "inputs.json.gz").read_bytes()))
    check_queries(data["targets"], primary)
    with (folder / "contrasts.csv").open(encoding="utf-8", newline="") as f:
        records = list(csv.DictReader(f))
    with (folder / "summary.csv").open(encoding="utf-8", newline="") as f:
        summaries = list(csv.DictReader(f))
    check(len(records) == 450 and len(summaries) == 9, "study size")
    max_logit = max_score = 0.0
    for seed, (pin, threshold) in PINS.items():
        forward = model(data["weights"][seed], pin)
        baseline = base64.b64decode(primary["baseline"][seed], validate=True)
        patches = dict(primary["patches"][f"test_only/0/{seed}"])
        for scope, sides in ENDPOINTS.items():
            rows = [row for row in records if row["seed"] == seed and row["scope"] == scope]
            check([int(row["tag"]) for row in rows] == list(range(1, 51)), "tag inventory")
            for q, row in zip(data["targets"], rows, strict=True):
                values = numbers(row)
                i = q["target"]
                original = struct.unpack_from("<f", baseline, 4 * i)[0]
                check(
                    values["score_full"] == original
                    and values["score_omit"] == patches.get(i, original),
                    "paired observations",
                )
                for corner, context, age in zip(CORNERS, (0, 0, 1, 1), (0, 1, 0, 1), strict=True):
                    logit, score = forward(q, sides, context, age)
                    max_logit = max(max_logit, abs(logit - values["logit_" + corner]))
                    max_score = max(max_score, abs(score - values["score_" + corner]))
                    check(
                        (score >= threshold) == (values["score_" + corner] >= threshold), "decision"
                    )
                for unit in ("score_", "logit_"):
                    a, b, c, d = (values[unit + corner] for corner in CORNERS)
                    interaction = (d - a) - (b - a) - (c - a)
                    check(abs(values[unit + "interaction"] - interaction) < 1e-11, "interaction")
                    for name, crossed in (("age", b), ("other", c)):
                        check(
                            abs(values[unit + name] - (crossed - a + interaction / 2)) < 1e-11,
                            "allocation",
                        )
            [panel] = [r for r in summaries if r["seed"] == seed and r["scope"] == scope]
            average = {k: mean(float(r[k]) for r in rows) for k in numbers(rows[0])}
            for name in CORNERS:
                average["hits_" + name] = sum(float(r["score_" + name]) >= threshold for r in rows)
            for unit in ("score_", "logit_"):
                average[unit + "delta"] = average[unit + "age"] + average[unit + "other"]
            check(numbers(panel).keys() == average.keys(), "summary fields")
            check(all(abs(float(panel[k]) - v) < 1e-11 for k, v in average.items()), "summary")
    check(max_score < 1e-5 and max_logit < 1e-4, "network replay")
    return max_score, max_logit


def details(folder):
    queries = json.loads(gzip.decompress((folder / "inputs.json.gz").read_bytes()))["targets"]
    for side, name in enumerate(("source", "destination")):
        slots = [
            (a, b) for q in queries for a, b in zip(q["full"][side], q["omit"][side], strict=True)
        ]
        print(
            name,
            "slots",
            len(slots),
            "changed events",
            sum(a[0] != b[0] for a, b in slots),
            "changed ages",
            sum(a[2] != b[2] for a, b in slots),
            "changed non-age inputs",
            sum(a[1] != b[1] or a[3:] != b[3:] for a, b in slots),
        )
    with (folder / "contrasts.csv").open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    for scope in ENDPOINTS:
        group = [r for r in rows if r["scope"] == scope]
        for seed, (_, cutoff) in PINS.items():
            hits = [
                {r["tag"] for r in group if r["seed"] == seed and float(r["score_" + k]) >= cutoff}
                for k in CORNERS
            ]
            print(
                scope,
                seed,
                "hits",
                *(len(s) for s in hits),
                "original hits shared by hybrid",
                len(hits[0] & hits[1]),
                len(hits[0] & hits[2]),
            )
        for unit in ("score_", "logit_"):
            avg = {k: mean(float(r[unit + k]) for r in group) for k in (*CORNERS, "age", "other")}
            fraction = avg["age"] / (avg["omit"] - avg["full"])
            print(
                scope,
                unit[:-1],
                *(f"{k}={val:.6f}" for k, val in avg.items()),
                f"ratio={fraction:.2%}",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE / "mechanism")
    parser.add_argument("--primary", type=Path, default=HERE / "results")
    parser.add_argument("--details", action="store_true")
    args = parser.parse_args()
    score, logit = verify(args.folder, args.primary)
    print(
        f"Verified 450 paired contrasts. Maximum score error {score:.3g}, logit error {logit:.3g}."
    )
    if args.details:
        details(args.folder)
