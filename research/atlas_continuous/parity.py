"""End-to-end control. Feed the sampled stream through the continuous implementation.

No omitted events have been restored in this control. The original paired fits and
the entire retained validation and test inventories must reproduce within tolerance.
"""

import argparse
import json
import tempfile
from pathlib import Path

import numpy as np
import polars as pl
from census import HERE, JOINT, V3, categories, require, sampled, save, sha
from detectors import NAMES, Panel, Prepared, configure, train
from history import Carry, host_columns, vectorize
from sklearn.metrics import average_precision_score


def control(out):
    configure()
    sample, _ = sampled()
    names = sorted(set(sample["source_host"]) | set(sample["destination_host"]))
    f = sample.rename(
        {
            "event_id": "id",
            "timestamp": "tick",
            "source_host": "src",
            "destination_host": "dst",
            "authentication_type": "auth",
            "logon_type": "logon",
        }
    )
    f = host_columns(
        f.with_columns(
            categories("auth"),
            categories("logon"),
            (~pl.col("success")).cast(pl.UInt8).alias("fail"),
            pl.col("id", "tick").cast(pl.UInt32),
        ),
        pl.Enum(names),
    )
    carry = Carry()
    temp = Prepared(100598)
    rows = []
    panel = None
    for part, lo, hi in [
        ("train", 0, 100598),
        ("validation", 100598, 200650),
        ("test", 200650, 450700),
    ]:
        tick = f["tick"].to_numpy()
        start = lo
        predictions = []
        while start < hi:
            end = min(hi, start + 65536)
            if end < hi:
                end = np.searchsorted(tick, tick[end - 1], side="right")
            chunk = f[start : int(end)]
            flow = chunk.select(V3["flow"]).to_numpy()
            enc = carry.encode(chunk, vectorize(chunk, flow), flow)
            if part == "train":
                temp.add(enc.gather(np.arange(len(chunk))))
            else:
                predictions.append(panel.predict(enc, np.zeros(len(chunk), np.uint8)))
            start = int(end)
        if part == "train":
            fits = temp.train(sample["label"].to_numpy()[:hi], out)
            del temp
            for k, record in fits.items():
                if k == "tree":
                    continue
                key = k.removeprefix("intact-")
                require(record["loss"] == V3["models"][key]["loss"], "Training losses " + key)
                with (
                    np.load(JOINT / (key + ".npz"), allow_pickle=False) as a,
                    np.load(out / (k + ".npz"), allow_pickle=False) as b,
                ):
                    require(a.files == b.files, "Tensor set")
                    for field in a.files:
                        np.testing.assert_array_equal(a[field], b[field])
            panel = Panel(out, fits)
            continue
        pred = np.vstack(predictions)
        np.testing.assert_array_equal(pred[:, :6], pred[:, 6:12])
        target = JOINT / (part + ".parquet")
        require(sha(target) == V3["outputs"][target.name], "Reference changed")
        original = pl.read_parquet(target)
        y = original["label"].to_numpy()
        require(
            np.array_equal(f["id"].to_numpy()[lo:hi], original["event_id"].to_numpy()),
            "Order mismatch",
        )
        for j, key in enumerate(NAMES[:6]):
            name = key.removeprefix("thin-")
            scores = pred[:, j]
            before = original[name].to_numpy()
            cut = V3["models"][name]["rule"]["threshold"]
            delta = np.abs(scores - before)
            require(delta.max() < 1e-6, "Numerical error")
            require(not np.any((scores >= cut) != (before >= cut)), "Different decisions")
            if part == "validation":
                require(train.study.budget_rule(scores).threshold == cut, "Cutoff changed")
            ap = average_precision_score(y, scores)
            old = average_precision_score(y, before)
            require(abs(ap - old) < 1e-12, "AP changed")
            rows.append(
                dict(
                    model=name,
                    partition=part,
                    events=len(scores),
                    alerts=int(np.sum(scores >= cut)),
                    changed=int(np.count_nonzero(delta)),
                    changedTags=int(np.count_nonzero(delta[y == 1])),
                    maxError=float(delta.max()),
                    AP=float(ap),
                    APError=abs(float(ap - old)),
                )
            )
    return dict(versions=configure(), weightsMatched=6, results=rows)


if __name__ == "__main__":
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--out", type=Path, default=HERE / "parity.json")
    dest = arg.parse_args().out
    with tempfile.TemporaryDirectory() as tmp:
        result = control(Path(tmp))
    if dest.exists():
        require(result == json.loads(dest.read_bytes()), "Prior control mismatch")
    else:
        save(dest, result)
    print(
        "Compared all six training trajectories, tensors and retained scores. Max error",
        max(row["maxError"] for row in result["results"]),
    )
