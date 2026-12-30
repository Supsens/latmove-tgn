"""Check the six fitted snapshots and independently recompute the browser examples."""

import ast
import csv
import hashlib
import json
import math
import struct
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent


def check(ok, message):
    if not ok:
        raise ValueError(message)


def array(record):
    # PyTorch exports only little-endian float32 vectors and matrices in this bundle.
    check(record[:8] == b"\x93NUMPY\x01\x00", "Unsupported NPY version")
    stop = 10 + int.from_bytes(record[8:10], "little")
    header = ast.literal_eval(record[10:stop].decode("ascii"))
    check(header["descr"] == "<f4" and not header["fortran_order"], "Unexpected tensor dtype")
    dimensions = header["shape"]
    raw = list(struct.unpack("<" + str(math.prod(dimensions)) + "f", record[stop:]))
    if len(dimensions) == 1:
        return raw
    n = dimensions[1]
    return [raw[i : i + n] for i in range(0, len(raw), n)]


def verify():
    results = HERE / "results"
    data = json.loads((HERE / "joint.json").read_bytes())
    receipt = json.loads((results / "receipt.json").read_bytes())
    for name, digest in receipt["outputs"].items():
        check(hashlib.sha256((results / name).read_bytes()).hexdigest() == digest, name)
    with (results / "metrics.csv").open(encoding="utf8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    check(len(rows) == 12, "Experiment inventory")
    for r in rows:
        tp, fn, fp, a, n = (
            int(r[k]) for k in ("matches", "misses", "unmatched", "alerts", "events")
        )
        check(a == tp + fp and int(r["positives"]) == tp + fn, "Counts")
        check(math.isclose(float(r["f1"]), 2 * tp / (2 * tp + fn + fp)), "F1")
        check(math.isclose(float(r["fpr"]), fp / (n - tp - fn)), "Unmatched rate")
        if r["split"] == "validation":
            check(
                a
                == 100
                == receipt["models"][r["model"] + "-" + r["seed"]]["rule"]["achieved_alert_count"],
                "Validation rule",
            )
    check([r for r in rows if r["split"] == "test"] == data["runs"], "Embedded metrics")
    selected = receipt["models"]["joint-42"]
    check(
        data["threshold"] == selected["rule"]["threshold"]
        and selected["rule"]["threshold_semantics"] == "inclusive",
        "Checkpoint cutoff",
    )
    check(
        selected["sha256"] == data["sha"] == receipt["outputs"]["joint-42.npz"], "Checkpoint hash"
    )
    with ZipFile(results / "joint-42.npz") as model:
        weights = {name[:-4]: array(model.read(name)) for name in model.namelist()}
    check(data["weights"] == weights, "Browser coefficients")

    def layer(x, name, relu=True):
        out = [
            sum(a * b for a, b in zip(x, row, strict=True)) + bias
            for row, bias in zip(weights[name + ".weight"], weights[name + ".bias"], strict=True)
        ]
        return [max(0, n) for n in out] if relu else out

    def vector(e, mask):
        x = []
        for field in ("auth", "logon"):
            vocab = data[field]
            category = e[field].strip().casefold()
            x.extend([float(category not in vocab), *(float(category == item) for item in vocab)])
        x.extend([not e["success"], e["source"] == e["destination"]])
        x.extend(
            [0.0] * 4
            if mask == "noFlow"
            else [math.log1p(e["count"]) / 5, math.log1p(e["bytes"]) / 15, e["tcp"], e["udp"]]
        )
        return x

    errors, flags = [], 0
    for example in data["cases"]:
        event = data["events"][example["id"]]
        for mode in ("score", "noSource", "noDestination", "noFlow"):
            head = vector(event, mode)
            for side, history in enumerate(example["history"]):
                pool = [0.0] * 32
                check(len(history) <= 4, "History length")
                for prior in history:
                    before = data["events"][prior["id"]]
                    age = event["time"] - before["time"]
                    check(age > 0, "History uses future information")
                    x = [*vector(before, mode), prior["role"], math.log1p(age) / math.log1p(86400)]
                    message = layer(layer(x, "message.0"), "message.2")
                    if mode != ("noSource", "noDestination")[side]:
                        pool = [a + b / 4 for a, b in zip(pool, message, strict=True)]
                head += pool
            score = 1 / (1 + math.exp(-layer(layer(head, "head.0"), "head.2", False)[0]))
            errors.append(abs(score - example[mode]))
            if mode == "score":
                flags += score >= data["threshold"]
                check(
                    (score >= data["threshold"]) == (example["score"] >= data["threshold"]),
                    "Alert mismatch",
                )
    check(len(errors) == 1064 and flags == 230 and max(errors) < 1e-5, "Inference mismatch")
    print(
        f"Verified 6 checkpoints, {len(errors)} scores, {flags} flags. "
        f"Max absolute error {max(errors):.3g}"
    )


if __name__ == "__main__":
    verify()
