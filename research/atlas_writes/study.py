"""Frozen retrieval and crossed refits on equal-volume random history schedules."""

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "atlas_continuous"))
from census import JOINT, V3, categories, require, save, sha
from detectors import SEEDS, configure, net, restored, train
from encode import (
    BRANCHES,
    CUT,
    DRAWS,
    FIELDS,
    HERE,
    check_histories,
    choose_rows,
    collect,
    describe,
    get_targets,
    histories,
    masks,
    read_sources,
)
from history import host_columns
from report import cutoff, rank_day
from sklearn.metrics import average_precision_score

DESIGN = "6a35bf51d6400a3f3fc7f96da774002453a7fe34544e664397ef9af83e208a50"
FIT = np.arange(CUT[1])
VAL, TEST = (np.arange(CUT[i], CUT[i + 1]) for i in (1, 2))


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validation_rule(seed):
    return V3["models"][f"auth-{seed}"]["rule"]["threshold"]


def original(seed):
    return restored(JOINT / f"auth-{seed}.npz", V3["models"][f"auth-{seed}"]["sha256"])


def tag_ledger(model, enc, labels, threshold):
    validation = net.predict(model, enc, VAL)
    test = net.predict(model, enc, TEST)
    rule = cutoff(validation, "schedule", threshold)
    rows = {}
    for name, scores, truth in (
        ("validation", validation, labels[VAL]),
        ("test", test, labels[TEST]),
    ):
        tagged = scores[truth]
        saved = rank_day(scores, tagged, [rule])
        observed = average_precision_score(truth, scores)
        rows[name] = dict(
            **saved,
            tagged=tagged.tolist(),
            scores=digest(scores.astype("<f4").tobytes()),
            crosscheck=float(observed),
        )
    return dict(rule=rule, **rows)


def code_pins():
    require(sha(HERE / "PROTOCOL.md") == DESIGN, "Protocol")
    others = configure()
    files = {
        "atlas_continuous/" + k + ".py": sha(HERE.parent / "atlas_continuous" / (k + ".py"))
        for k in ("detectors", "history", "census", "report")
    }
    files.update(
        {"atlas_writes/" + n: sha(HERE / n) for n in ("PROTOCOL.md", "study.py", "encode.py")}
    )
    return dict(code=files, shared=others)


def archived_check():
    """An exact check of the new reader on the previously released study."""
    code_pins()
    raw, ids, tags = get_targets()
    names = sorted(set(raw["source_host"]) | set(raw["destination_host"]))
    selected = raw.rename(
        {
            "event_id": "id",
            "timestamp": "tick",
            "source_host": "src",
            "destination_host": "dst",
            "authentication_type": "auth",
            "logon_type": "logon",
        }
    )
    selected = host_columns(
        selected.with_columns(
            categories("auth"),
            categories("logon"),
            (~pl.col("success")).cast(pl.UInt8).alias("fail"),
            pl.col("id", "tick").cast(pl.UInt32),
        ),
        pl.Enum(names),
    ).select(FIELDS)
    np.testing.assert_array_equal(selected["id"].to_numpy(), ids)
    enc = histories(selected, selected)
    check_histories(
        selected, selected, enc, np.r_[np.flatnonzero(tags), np.arange(0, len(selected), 251)]
    )
    for seed in SEEDS:
        fitted, losses = train.fit(enc, tags[FIT], seed)
        require(losses == V3["models"][f"auth-{seed}"]["loss"], "Losses")
        for k, v in original(seed).state_dict().items():
            np.testing.assert_array_equal(fitted.state_dict()[k].numpy(), v.numpy())
        for split, ix in (("validation", VAL), ("test", TEST)):
            actual = net.predict(fitted, enc, ix)
            stored = pl.read_parquet(JOINT / (split + ".parquet"))[f"auth-{seed}"].to_numpy()
            np.testing.assert_array_equal(actual, stored)
            if split == "validation":
                require(cutoff(actual, "schedule")["threshold"] == validation_rule(seed), "Cutoff")
        print(
            "Reproduced every parameter, training loss, threshold and 350,102 scores",
            seed,
            flush=True,
        )


def perform(draw, data, queries, tags, inputs):
    positive = queries["id"].to_numpy()[tags]
    schedules, logging = masks(positive, draw)
    point = np.r_[np.flatnonzero(tags), np.arange(0, len(queries), 1021)]
    exposures = {}
    encoders = {}
    for branch, ids in schedules.items():
        writers = choose_rows(data, ids)
        enc = histories(queries, writers)
        checked = check_histories(queries, writers, enc, point)
        exposures[branch] = dict(checked=checked, **describe(enc, queries, positive))
        encoders[branch] = enc
    runs = []
    for seed in SEEDS:
        for fit in ("frozen", *BRANCHES):
            if fit == "frozen":
                model, losses = original(seed), []
                fixed = validation_rule(seed)
            else:
                model, losses = train.fit(encoders[fit], tags[FIT], seed)
                fixed = None
            fingerprint = digest(
                b"".join(
                    v.detach().contiguous().numpy().tobytes() for v in model.state_dict().values()
                )
            )
            for evaluation in BRANCHES:
                result = tag_ledger(model, encoders[evaluation], tags, fixed)
                runs.append(
                    dict(
                        seed=seed,
                        fit=fit,
                        evaluation=evaluation,
                        sha=fingerprint,
                        loss=losses,
                        **result,
                    )
                )
    return dict(draw=draw, inputs=inputs, selection=logging, occupancy=exposures, runs=runs)


def run(scratch):
    pins = code_pins()
    data, queries, tags, inventory = read_sources(scratch)
    controls = dict(inventory=inventory, **pins)
    start = time.perf_counter()
    for draw in DRAWS:
        where = scratch / f"draw{draw:02d}.json"
        if where.exists():
            prior = json.loads(where.read_bytes())
            require(
                prior["inputs"] == controls and prior["draw"] == draw and len(prior["runs"]) == 18,
                "Inconsistent restart",
            )
            continue
        save(where, perform(draw, data, queries, tags, controls))
        print(
            "Paired write schedules",
            draw,
            "elapsed",
            round(time.perf_counter() - start, 2),
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["check", "collect", "score"])
    p.add_argument("--root", type=Path)
    p.add_argument("--scratch", type=Path)
    q = p.parse_args()
    if q.command == "check":
        archived_check()
    elif q.command == "collect":
        collect(q.root, q.scratch)
    else:
        run(q.scratch)
