"""Fit the paired temporal graph experiment on the existing enriched LANL partitions."""

import argparse
import csv
import hashlib
import io
import json
import sys
from dataclasses import asdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import polars as pl
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from results_final_delivery.supervised_temporal_shadow import network as net  # noqa: E402
from results_final_delivery.supervised_temporal_shadow import study  # noqa: E402

FLOW = ["feature_flow_" + f + "_1800s" for f in ("count", "bytes", "tcp_fraction", "udp_fraction")]
SEEDS = [42, 43, 44]
METHODS = ("auth", "joint")


def prepare():
    frames = []
    with ZipFile(study.PACKAGE) as z:
        for name, count in zip(
            ("train", "validation", "test"), (100598, 100052, 250050), strict=True
        ):
            data = z.read("dataset/" + name + ".parquet")
            if hashlib.sha256(data).hexdigest() != study.LANL_SHA[name]:
                raise ValueError("Changed LANL partition: " + name)
            f = pl.read_parquet(io.BytesIO(data), columns=["event_id", *net.FIELDS, *FLOW, "label"])
            f = f.sort("timestamp", "event_id")
            if len(f) != count or sum(f.null_count().row()) or f["event_id"].n_unique() != count:
                raise ValueError("Invalid partition")
            for earlier in frames:
                study.ensure_after(earlier, f)
            frames.append(f)

    vocab = net.Vocabulary.fit(frames[0])
    frame = pl.concat(frames)
    enc = net.encode(frame, vocab)
    flow = frame.select(FLOW).to_numpy().astype("float64")
    if not np.isfinite(flow).all() or np.any(flow < 0) or np.any(flow[:, 2:] > 1):
        raise ValueError("Invalid prior flow features")
    # Fixed scales keep absent flow windows at zero. No test-fitted transforms.
    flow[:, :2] = np.log1p(flow[:, :2]) / [5, 15]
    enc.current = np.column_stack((enc.current, np.zeros_like(flow, dtype=np.float32)))
    return frame, vocab, enc, flow.astype(np.float32)


def fit(enc, y, seed):
    torch.manual_seed(seed)
    model = net.TemporalNet(enc.current.shape[1])
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.01)
    weight = float(np.sqrt((len(y) - y.sum()) / y.sum()))
    bce = torch.nn.BCEWithLogitsLoss(pos_weight=torch.tensor(weight))
    rng = np.random.default_rng(seed)
    ids = np.arange(len(y))
    current, msg, mask = net.tensors(enc, ids)
    labels = torch.tensor(y, dtype=torch.float32)
    losses = []
    for _ in range(8):
        total = 0.0
        for batch in torch.from_numpy(rng.permutation(len(y))).split(512):
            optimizer.zero_grad()
            logits = model(current[batch], msg[batch], mask[batch])
            loss = bce(logits, labels[batch])
            loss.backward()
            optimizer.step()
            total += float(loss.detach()) * len(batch)
        losses.append(total / len(y))
    return model.eval(), losses


def dump(path, data):
    path.write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8", newline="\n"
    )


def run(out):
    if out.exists():
        raise ValueError("Choose a new results directory")
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    frame, vocab, enc, flow = prepare()
    labels = frame["label"].to_numpy()
    training, val, test = (
        np.arange(100598),
        np.arange(100598, 200650),
        np.arange(200650, len(frame)),
    )
    out.mkdir(parents=True)
    rows = []
    results = {
        "partitions": study.LANL_SHA,
        "seeds": SEEDS,
        "epochs": 8,
        "torch": str(torch.__version__),
        "flow": FLOW,
        "auth": vocab.auth,
        "logon": vocab.logon,
        "models": {},
    }
    ledgers = {
        "validation": frame[val].select("event_id", "timestamp", "label"),
        "test": frame[test].select("event_id", "timestamp", "label"),
    }
    for seed in SEEDS:
        for method in METHODS:
            name = f"{method}-{seed}"
            enc.current[:, -4:] = flow if method == "joint" else 0.0
            model, losses = fit(enc, labels[training], seed)
            checkpoint = out / (name + ".npz")
            np.savez(checkpoint, **{k: v.detach().numpy() for k, v in model.state_dict().items()})
            validation = net.predict(model, enc, val)
            rule = study.budget_rule(validation)
            results["models"][name] = {
                "loss": losses,
                "rule": asdict(rule),
                "sha256": net.sha(checkpoint),
            }
            for split, ids, scores in (
                ("validation", val, validation),
                ("test", test, net.predict(model, enc, test)),
            ):
                values = study.metrics(labels[ids], scores, rule)
                values["fpr"] = values["unmatched"] / (len(ids) - values["positives"])
                rows.append(dict(split=split, model=method, seed=seed, **values))
                ledgers[split] = ledgers[split].with_columns(pl.Series(name, scores))
                print(
                    split,
                    name,
                    values["average_precision"],
                    values["f1"],
                    values["fpr"],
                    values["matches"],
                    values["unmatched"],
                    rule.threshold,
                    flush=True,
                )
    for split, frame in ledgers.items():
        frame.write_parquet(out / f"{split}.parquet")
    with (out / "metrics.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    results["outputs"] = {p.name: net.sha(p) for p in sorted(out.iterdir()) if p.is_file()}
    dump(out / "receipt.json", results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    run(parser.parse_args().out)
