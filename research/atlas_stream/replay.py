"""Aligned LANL prefix experiment. Run from the project root with python -B."""

import argparse
import csv
import hashlib
import io
import json
import os
import platform
import sys
from pathlib import Path
from zipfile import ZipFile

os.environ["POLARS_MAX_THREADS"] = "2"

import numpy as np
import polars as pl
import torch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))

from research.atlas_stream.verify import publish, verify  # noqa: E402
from results_final_delivery.supervised_temporal_shadow import network as net  # noqa: E402

SEEDS = (42, 43, 44)
ARMS = ("sampled", "history", "full")
FROZEN = ROOT / "research/atlas_joint/results"
EVENTS = ROOT / "research/atlas_events"
CACHE = ROOT / ".build/observed-lanl-shifts"
COLS = ["event_id", *net.FIELDS]
PINS = {
    FROZEN / "receipt.json": "6ca8fc9747879c310fe77b095b654a13db372b3950776b5819738329068c5b29",
    EVENTS / "receipt.json": "34d0e449762dc603ff26c0013a5887ff39d516917233920d1230aad1778b815f",
    Path(net.__file__): "9e333ef85bdb47e0684dc95ec8cbfc7796c385af38dfca828d9316cfcd5cfcef",
}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def inputs():
    pins = dict(PINS)
    for path, digest in PINS.items():
        check(net.sha(path) == digest, f"Changed input {path}")
    joint = json.loads((FROZEN / "receipt.json").read_bytes())
    events = json.loads((EVENTS / "receipt.json").read_bytes())
    paths = {}
    for name in ("archive", "intervals", "terminals"):
        rel, digest = events["inputs"][name]
        paths[name] = ROOT / rel
        pins[paths[name]] = digest
    pins[EVENTS / "prefix_workload.csv"] = events["outputs"]["prefix_workload.csv"]
    pins[FROZEN / "validation.parquet"] = joint["outputs"]["validation.parquet"]
    for seed in SEEDS:
        key = f"auth-{seed}"
        pins[FROZEN / (key + ".npz")] = joint["models"][key]["sha256"]
    pins.update({CACHE / k: v for k, v in events["prefix_fragments"].items()})
    for path, digest in pins.items():
        check(net.sha(path) == digest, f"Changed input {path}")
    parts = {}
    with ZipFile(paths["archive"]) as archive:
        for k, digest in joint["partitions"].items():
            buf = archive.read(f"dataset/{k}.parquet")
            check(hashlib.sha256(buf).hexdigest() == digest, f"Invalid {k} partition")
            parts[k] = pl.read_parquet(io.BytesIO(buf), columns=[*COLS, "label"]).sort(
                "timestamp", "event_id"
            )
    test = parts["test"]
    check(
        test["event_id"].is_sorted()
        and test["event_id"].n_unique() == 250050
        and test.height == 250050
        and test["label"].sum() == 50,
        "Test inventory",
    )
    vocab = net.Vocabulary.fit(parts["train"].select(net.FIELDS))
    check(vocab == net.Vocabulary(tuple(joint["auth"]), tuple(joint["logon"])), "Vocabulary")
    validation = pl.read_parquet(FROZEN / "validation.parquet")
    check(validation["event_id"].equals(parts["validation"]["event_id"]), "Validation IDs")
    models, cutoffs = {}, {}
    for seed in SEEDS:
        key = f"auth-{seed}"
        model = net.TemporalNet(vocab.width + 4)
        with np.load(FROZEN / (key + ".npz"), allow_pickle=False) as p:
            model.load_state_dict({k: torch.from_numpy(p[k]) for k in p.files}, strict=True)
        models[seed] = model.eval()
        rule = joint["models"][key]["rule"]
        cutoffs[seed] = rule["threshold"]
        scores = validation[key].to_numpy()
        check(
            rule["threshold_semantics"] == "inclusive"
            and len(scores) == 100052
            and np.partition(scores, -100)[-100] == cutoffs[seed]
            and (scores >= cutoffs[seed]).sum() == 100,
            "Frozen rule",
        )
    intervals = pl.read_csv(paths["intervals"]).sort("shift_start")
    work = pl.read_csv(EVENTS / "prefix_workload.csv").sort("shift_start")
    check(
        intervals.height == 7
        and intervals.select(
            "shift_start", "last_tag_second", "sampled_logons", "full_logons", "tagged_terminals"
        ).rows()
        == work.select(
            "shift_start", "last_second", "sample_events", "full_events", "linked_tags"
        ).rows(),
        "Interval mismatch",
    )
    sources = parts["train"].filter(pl.col("label") == 1)["source_host"].unique().to_list()
    metadata = dict(
        inputs={k.relative_to(ROOT).as_posix(): v for k, v in pins.items()},
        partitions=joint["partitions"],
        python=platform.python_version(),
        numpy=np.__version__,
        polars=pl.__version__,
        torch=str(torch.__version__),
    )
    return (
        vocab,
        models,
        cutoffs,
        intervals,
        test,
        pl.read_csv(paths["terminals"]),
        events["prefix_fragments"],
        sources,
        metadata,
    )


def score(frame, vocab, models):
    # No annotations or event ordinals reach the encoder.
    enc = net.encode(frame.select(net.FIELDS), vocab)
    for side in range(2):
        for slot in range(net.K):
            ix = enc.index[:, side, slot]
            check(np.all((ix < 0) | (enc.time[ix] < enc.time)), "Noncausal message")
    enc.current = np.column_stack((enc.current, np.zeros((len(frame), 4), np.float32)))
    ids = np.arange(len(frame))
    scores = {}
    for seed, model in models.items():
        x = net.predict(model, enc, ids)
        scores[seed] = x.astype("<f4")
        check(np.isfinite(x).all() and np.array_equal(x, scores[seed]), "Invalid scores")
    return scores, enc


def context_rows(start, name, frame, enc, pos):
    ids = frame["event_id"].to_numpy()
    for p in pos:
        row = dict(start=start, timeline=name, id=str(ids[p]), second=int(enc.time[p]))
        for side, field in enumerate(("source", "destination")):
            row[field] = json.dumps(
                [
                    [str(ids[j]), int(enc.time[p] - enc.time[j]), int(enc.role[p, side, k])]
                    for k, j in enumerate(enc.index[p, side])
                    if j >= 0
                ],
                separators=(",", ":"),
            )
        yield row


def prefix(iv, test, terminals, fragments, sources, vocab, models):
    start, end = iv["shift_start"], iv["last_tag_second"]
    paths = sorted(CACHE.glob(f"{start}-*.parquet"))
    check(
        {p.name for p in paths} == {k for k in fragments if k.startswith(f"{start}-")},
        "Unpinned fragment",
    )
    full = pl.read_parquet(paths, columns=COLS).sort("event_id")
    thin = test.filter(pl.col("timestamp").is_between(start, end))
    ids = full["event_id"].to_numpy()
    times = full["timestamp"].to_numpy()
    offsets = thin["event_id"].to_numpy() - ids[0]
    check(
        len(full) == iv["full_logons"]
        and len(thin) == iv["sampled_logons"]
        and times[0] == start
        and times[-1] == end
        and np.all(np.diff(ids) == 1)
        and np.all(np.isin(np.diff(times), [0, 1]))
        and offsets.min() >= 0
        and offsets.max() < len(full)
        and full[offsets].equals(thin.select(COLS)),
        "Misaligned observations",
    )
    sampled, small_enc = score(thin, vocab, models)
    complete, big_enc = score(full, vocab, models)
    # Test invariance to suffix removal and to a changed reference separately.
    short, _ = score(full.head(4096), vocab, models)
    shuffled = thin.with_columns(pl.col("label").shuffle(seed=42))
    check(not thin["label"].equals(shuffled["label"]), "Ineffective label shuffle")
    permuted, _ = score(shuffled, vocab, models)
    for seed in models:
        check(np.array_equal(short[seed], complete[seed][:4096]), "Suffix affected scores")
        check(np.array_equal(permuted[seed], sampled[seed]), "Label affected scores")
    pos = np.flatnonzero(thin["label"].to_numpy())
    fields = ["event_id", "timestamp", "source_host", "destination_host"]
    tags = terminals.filter(pl.col("shift_start") == start).sort("event_id")
    check(
        len(pos) == iv["tagged_terminals"]
        and thin[pos].select(fields).equals(tags.select(fields))
        and thin["timestamp"][int(pos[-1])] == end,
        "Tag reference mismatch",
    )
    context = list(context_rows(start, "sampled", thin, small_enc, pos))
    context.extend(context_rows(start, "full", full, big_enc, offsets[pos]))
    lookup = [f["source_host"].is_in(sources).to_numpy() for f in (thin, full)]
    check(lookup[0][pos].all() and np.array_equal(lookup[1][offsets], lookup[0]), "Source control")
    vectors = {}
    for seed in SEEDS:
        matched = complete[seed][offsets]
        for arm, x in zip(ARMS, (sampled[seed], matched, complete[seed]), strict=True):
            p = offsets[pos] if arm == "full" else pos
            vectors[seed, arm] = x, x[p], int(lookup[arm == "full"].sum())
    return vectors, context, (int(ids[0]), int(ids[-1]))


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    (vocab, models, cutoffs, intervals, test, terminals, fragments, sources, metadata) = inputs()
    starts, context, bounds, data = [], [], {}, {}
    last_time = last_id = -1
    for iv in intervals.iter_rows(named=True):
        a = iv["shift_start"]
        print(f"Scoring {a} ({iv['full_logons']:,} events)", flush=True)
        data[a], rows, bounds[a] = prefix(iv, test, terminals, fragments, sources, vocab, models)
        check(a > last_time and bounds[a][0] > last_id, "Overlapping prefixes")
        last_time, last_id = iv["last_tag_second"], bounds[a][1]
        starts.append(a)
        context.extend(rows)
    refs = [r for r in context if r["timeline"] == "sampled"]
    check(len(refs) == 50 and len({r["id"] for r in refs}) == 50, "Missing tags")
    queues, ranks = [], []
    for seed in SEEDS:
        for arm in ARMS:
            z = np.concatenate([data[a][seed, arm][1] for a in starts])
            for a in starts:
                x, tagged, control = data[a][seed, arm]
                head = dict(seed=seed, arm=arm, start=a)
                queues.append(
                    dict(
                        **head,
                        rows=len(x),
                        tags=len(tagged),
                        threshold=cutoffs[seed],
                        alerts=int((x >= cutoffs[seed]).sum()),
                        hits=int((tagged >= cutoffs[seed]).sum()),
                        source_control=control,
                        first_full_id=bounds[a][0],
                        last_full_id=bounds[a][1],
                        scores_sha256=hashlib.sha256(x.tobytes()).hexdigest(),
                    )
                )
                ordered = np.sort(x)
                ge = len(x) - np.searchsorted(ordered, z)
                gt = len(x) - np.searchsorted(ordered, z, side="right")
                for ref, u, hi, lo in zip(refs, z, ge, gt, strict=True):
                    ranks.append(
                        dict(
                            **head, id=ref["id"], score=float(u), above=int(lo), equal=int(hi - lo)
                        )
                    )
            print(
                seed,
                arm,
                sum(q["alerts"] for q in queues if q["seed"] == seed and q["arm"] == arm),
                flush=True,
            )
    out.mkdir(exist_ok=True, parents=True)
    write_csv(out / "queues.csv", queues)
    write_csv(out / "counts.csv", ranks)
    write_csv(out / "context.csv", context)
    (out / "inputs.json").write_bytes(
        (json.dumps(metadata, indent=2, sort_keys=True) + "\n").encode()
    )
    publish(out)
    summary = verify(out, inputs=True)
    # Independent pooled AP from direct comparisons, without searchsorted or the exported ledger.
    for row in summary["pooled"]:
        key = row["seed"], row["arm"]
        x = np.concatenate([data[a][key][0] for a in starts])
        z = np.concatenate([data[a][key][1] for a in starts])
        direct = np.mean([np.count_nonzero(z >= v) / np.count_nonzero(x >= v) for v in z])
        check(abs(direct - row["ap"]) < 1e-14, "Direct pooled AP mismatch")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE)
    run(parser.parse_args().out)
