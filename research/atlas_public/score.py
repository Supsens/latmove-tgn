"""Transfer six fixed LANL detectors to three previously examined public corpora."""

import argparse
import base64
import csv
import gzip
import json
import sys
from pathlib import Path
from statistics import mean

import numpy as np
import polars as pl
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from research.atlas_joint import train  # noqa: E402
from results_final_delivery.multisite_paths import audit as chains  # noqa: E402

net = train.net
FROZEN = ROOT / "research/atlas_joint/results"
SYN = ROOT / "results_final_delivery/cloud/raw/prep/synthetic-auth"
UNR = ROOT / ".build/unraveled-shadow-data/partial-standard-v1"
RBA = ROOT / ".build/multisite-rba-v1"
CHAIN = ROOT / "results_final_delivery/multisite_paths"
PINS = {
    CHAIN / "truth.parquet": "d52e9fba95ef17da112fca2ae525cabf9a4299a934f73aed510ea8d8a1a69d7f",
    CHAIN
    / "truth-receipt.json": "65fc3b69b79c5ac04942147b845eead41c61c46f3b7eebe89de3a12a03d84bf5",
    FROZEN / "receipt.json": "6ca8fc9747879c310fe77b095b654a13db372b3950776b5819738329068c5b29",
    SYN / "manifest.json": "831b248179366f3d70ef0e7c79f3de6a0103a0b760e1bd9854d45a6106a3786e",
    SYN / "train.parquet": "bf7c7120565eb570e996a31b02c99c7bf82044161288fb59b05ac223e45cb00d",
    SYN / "validation.parquet": "92eae08b6d8bb10b48e97a01de7e81039f6c897f4795a7723b8588e127c0355a",
    SYN / "test.parquet": "fea7b88340dd7605fe524139d3deb649137ce8bf43a950f0c3e4bc3f1e81481e",
    UNR / "intake.json": "1f1bec81d9c51d371775ef30e38ad3b6d6ceed76b1c176ea9da02c9feb0fc970",
    RBA / "receipt.json": "cfaafa92e87ab4ce7e8fa86420b722e9962fb9c521f8fed5aa98aecd85873820",
}
SEEDS = [42, 43, 44]
VARIANTS = ["auth", "joint"]
SITES = {
    "lanl": (
        "LANL",
        "https://csr.lanl.gov/data/cyber1/",
        "Enriched chronological test, days 21\u201329. Source-domain reference.",
        "Red-team annotation match",
        250050,
        50,
        200650,
        1,
    ),
    "synthetic": (
        "Synthetic enterprise",
        "https://www.kaggle.com/datasets/codewithdaniel1/synthetic-enterprise-auth-logs",
        "Public simulation. Days 1\u201315 supply history and days 16\u201330 supply test rows.",
        "Publisher malicious sign-in",
        90000,
        42300,
        90000,
        1,
    ),
    "unraveled": (
        "Unraveled",
        "https://fkie-cad.github.io/COMIDDS/content/datasets/unraveled/",
        "Semi-synthetic. Ten of fourteen source files, independent host timelines.",
        "Lateral Movement stage",
        1992,
        27,
        0,
        9,
    ),
    "rba": (
        "RBA",
        "https://github.com/das-group/rba-dataset",
        "Synthesized single sign-on service. First 200,000 records plus the tied second.",
        "Account takeover",
        200001,
        3,
        0,
        1,
    ),
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def checked_inputs():
    pins = dict(PINS)
    for path, expected in PINS.items():
        check(net.sha(path) == expected, f"Changed source {path.name}")
    receipt = json.loads((FROZEN / "receipt.json").read_bytes())
    unr = json.loads((UNR / "intake.json").read_bytes())
    rba = json.loads((RBA / "receipt.json").read_bytes())
    for folder, files in [
        (FROZEN, receipt["outputs"]),
        (RBA, rba["files_sha256"]),
        (UNR, {"events.parquet": unr["normalized_parquet_sha256"]}),
    ]:
        for name, expected in files.items():
            check(net.sha(folder / name) == expected, f"Changed source {name}")
            pins[folder / name] = expected
    check(receipt["seeds"] == SEEDS and receipt["flow"] == train.FLOW, "Changed model protocol")
    check(unr["included_files"] == 10 and unr["included_capture_hosts"] == 9, "Unraveled scope")
    check(rba["boundary_ties"] == 1 and rba["rows"] == 200001, "RBA prefix")
    return receipt, {p.relative_to(ROOT).as_posix(): h for p, h in pins.items()}


def load_models(receipt):
    vocab = net.Vocabulary(tuple(receipt["auth"]), tuple(receipt["logon"]))
    models = {}
    for variant in VARIANTS:
        for seed in SEEDS:
            key = f"{variant}-{seed}"
            model = net.TemporalNet(vocab.width + 4)
            with np.load(FROZEN / (key + ".npz"), allow_pickle=False) as p:
                model.load_state_dict({k: torch.from_numpy(p[k]) for k in p.files}, strict=True)
            models[key] = model.eval()
    return vocab, models


def predict_stream(stream, skip, vocab, models):
    # There is no network-flow telemetry on any target. Never infer it from outcomes.
    check(set(stream.columns) == set(net.FIELDS), "Only passive fields may be scored")
    enc = net.encode(stream, vocab)
    enc.current = np.column_stack((enc.current, np.zeros((len(stream), 4), dtype=np.float32)))
    ids = np.arange(skip, len(stream))
    return {key: net.predict(model, enc, ids) for key, model in models.items()}


def source_replay(vocab, models, receipt):
    # Independently reproduce all validation and test predictions from the six checkpoints.
    frame, original, enc, flow = train.prepare()
    check(vocab == original, "Changed training vocabulary")
    saved = {}
    for split, start, stop in [("validation", 100598, 200650), ("test", 200650, len(frame))]:
        table = pl.read_parquet(FROZEN / (split + ".parquet"))
        check(
            frame[start:stop]
            .select("event_id", "timestamp", "label")
            .equals(table.select("event_id", "timestamp", "label")),
            "Changed LANL keys",
        )
        for key, model in models.items():
            enc.current[:, -4:] = flow if key.startswith("joint") else 0
            scores = net.predict(model, enc, np.arange(start, stop))
            check(np.array_equal(scores, table[key].to_numpy()), f"LANL score mismatch {key}")
            if split == "validation":
                rule = receipt["models"][key]["rule"]
                edge = np.partition(scores, -100)[-100]
                strict = (scores >= edge).sum() > 100
                check(
                    edge == rule["threshold"]
                    and strict == (rule["threshold_semantics"] == "strict"),
                    "LANL rule mismatch",
                )
            else:
                saved[key] = scores
    return frame["label"].to_numpy()[200650:], saved


def targets():
    frames = [
        pl.read_parquet(SYN / (k + ".parquet"), columns=[*net.FIELDS, "label"])
        for k in ("train", "validation", "test")
    ]
    check([len(f) for f in frames] == [71891, 18109, 90000], "Synthetic split sizes")
    check(frames[1]["timestamp"].max() < frames[2]["timestamp"].min(), "Tied boundary")
    yield (
        "synthetic",
        [(pl.concat(frames).select(net.FIELDS), 90000)],
        frames[-1]["label"].to_numpy(),
    )
    data = pl.read_parquet(UNR / "events.parquet")
    hosts = data.partition_by("cohort", maintain_order=True)
    yield (
        "unraveled",
        [(f.select(net.FIELDS), 0) for f in hosts],
        np.concatenate([f["label"].to_numpy() for f in hosts]),
    )
    events = pl.read_parquet(RBA / "events.parquet")
    labels = pl.read_parquet(RBA / "labels.parquet")
    check(
        events["event_id"].equals(labels["event_id"])
        and events["event_id"].n_unique() == len(events),
        "Misaligned RBA labels",
    )
    yield "rba", [(events.select(net.FIELDS), 0)], labels["label"].to_numpy()


def bits(mask):
    return base64.b64encode(np.packbits(mask).tobytes()).decode("ascii")


def metrics(y, s, rule):
    check(len(y) == len(s) and np.isfinite(s).all() and np.isin(y, [0, 1]).all(), "Invalid scores")
    threshold = rule["threshold"]
    strict = rule["threshold_semantics"] == "strict"
    flags = s > threshold if strict else s >= threshold
    tp = int(y[flags].sum())
    fp = int(flags.sum()) - tp
    fn = int(y.sum()) - tp
    tn = len(y) - tp - fp - fn
    order = np.argsort(-s, kind="stable")
    sorted_y = y[order]
    ends = np.r_[np.diff(s[order]) != 0, True]
    totals = np.cumsum(sorted_y)[ends]
    ap = float((np.diff(totals, prepend=0) * totals / (1 + np.flatnonzero(ends))).sum() / y.sum())
    # No timestamps, hosts, account identifiers or absolute scores leave the score replay.
    ledger = dict(labels=bits(sorted_y), ends=bits(ends), flags=bits(flags[order]))
    return dict(
        threshold=threshold,
        operator=">" if strict else ">=",
        ap=ap,
        recall=tp / (tp + fn),
        f1=2 * tp / (2 * tp + fp + fn),
        fpr=fp / (fp + tn),
        alerts=tp + fp,
        tp=tp,
        fp=fp,
        fn=fn,
        tn=tn,
    ), ledger


def summarize(site, y, scores, receipt, ledger):
    name, url, scope, target, n, positives, warmup, streams = SITES[site]
    check(len(y) == n and y.sum() == positives, "Changed evaluation cohort")
    models = []
    for variant in VARIANTS:
        runs = []
        for seed in SEEDS:
            key = f"{variant}-{seed}"
            row, packed = metrics(y, scores[key], receipt["models"][key]["rule"])
            ledger[site + "-" + key] = packed
            runs.append(dict(seed=seed, **row))
            print(site, key, round(row["ap"], 7), row["tp"], row["fp"], flush=True)
        summary = {}
        for field in ("ap", "recall", "f1", "fpr", "alerts", "tp", "fp", "fn", "tn"):
            values = [r[field] for r in runs]
            summary[field] = mean(values)
            summary[field + "Min"] = min(values)
            summary[field + "Max"] = max(values)
        models.append(dict(id=variant, **summary, runs=runs))
    return dict(
        id=site,
        name=name,
        url=url,
        scope=scope,
        target=target,
        events=n,
        positives=positives,
        warmup=warmup,
        streams=streams,
        flow=site == "lanl",
        models=models,
    )


def group_coverage(scores, receipt):
    """Join publisher groups only after prediction. Test if any group is a complete walk."""
    truth = pl.read_parquet(CHAIN / "truth.parquet")
    test = pl.read_parquet(SYN / "test.parquet")
    keys = ["event_id", "timestamp"]
    tagged = test.filter(
        (pl.col("label") == 1) & (pl.col("source_host") != pl.col("destination_host"))
    )
    check(tagged.select(keys).sort(keys).equals(truth.select(keys).sort(keys)), "Chain member IDs")
    linked = truth.join(tagged, on=keys, validate="1:1").sort("chain", "position")
    adjacent = pl.col("chain") == pl.col("chain").shift(1)
    broken = linked.filter(
        adjacent & (pl.col("source_host") != pl.col("destination_host").shift(1))
    )
    lengths = linked.group_by("chain").len()
    check(
        linked.filter(adjacent & (pl.col("timestamp") <= pl.col("timestamp").shift(1))).is_empty(),
        "Non-increasing chain clock",
    )
    check(
        lengths.filter(pl.col("len") > 1).height == broken["chain"].n_unique() == 10249,
        "Directed group continuity changed",
    )
    rows = []
    positive = test["label"].to_numpy() == 1
    same = (test["source_host"] == test["destination_host"]).to_numpy()
    for key, values in scores.items():
        rule = receipt["models"][key]["rule"]
        threshold = rule["threshold"]
        flags = (
            values >= threshold
            if rule["threshold_semantics"] == "inclusive"
            else values > threshold
        )
        ledger = test.select(keys).with_columns(pl.Series("flag", flags))
        summary = chains.evaluate(truth, test, ledger)
        model, seed = key.split("-")
        rows.append(
            dict(
                model=model,
                seed=seed,
                **summary,
                tagged_self_loops=int((positive & same).sum()),
                tagged_directed=int((positive & ~same).sum()),
                self_loop_hits=int((positive & same & flags).sum()),
                directed_hits=int((positive & ~same & flags).sum()),
            )
        )
        print(
            key,
            "first/any/all",
            *(
                summary[k]
                for k in ("first_edge_alerted", "any_edge_alerted", "all_members_alerted")
            ),
            flush=True,
        )
    return rows


def build(out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    receipt, pins = checked_inputs()
    vocab, models = load_models(receipt)
    ledger = {}
    sites = []
    for site, streams, y in targets():
        check(len(streams) == SITES[site][-1], "Clock count changed")
        parts = [predict_stream(stream, skip, vocab, models) for stream, skip in streams]
        scores = {key: np.concatenate([p[key] for p in parts]) for key in models}
        sites.append(summarize(site, y, scores, receipt, ledger))
        if site == "synthetic":
            group_rows = group_coverage(scores, receipt)
    y, scores = source_replay(vocab, models, receipt)
    sites.insert(0, summarize("lanl", y, scores, receipt, ledger))
    out.mkdir(parents=True, exist_ok=True)
    rows = [
        dict(site=s["id"], model=m["id"], **r)
        for s in sites
        for m in s["models"]
        for r in m["runs"]
    ]
    for filename, records in (("runs.csv", rows), ("group_coverage.csv", group_rows)):
        with (out / filename).open("w", encoding="utf8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(records)
    payload = dict(seeds=SEEDS, sites=sites)
    (out / "transfer.json").write_bytes(
        (json.dumps(payload, indent=2, allow_nan=False) + "\n").encode()
    )
    packed = json.dumps(ledger, sort_keys=True, separators=(",", ":")).encode("ascii")
    (out / "ranks.json.gz").write_bytes(gzip.compress(packed, mtime=0))
    outputs = {
        f: net.sha(out / f)
        for f in ("runs.csv", "group_coverage.csv", "transfer.json", "ranks.json.gz")
    }
    audit = dict(
        inputs=pins,
        outputs=outputs,
        torch=str(torch.__version__),
        numpy=np.__version__,
        polars=pl.__version__,
    )
    (out / "receipt.json").write_bytes((json.dumps(audit, indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    build(parser.parse_args().out)
