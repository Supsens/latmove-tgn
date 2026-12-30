"""Paired browser cases. Score both fits on both histories for the same 266 sign-ins."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import torch
from census import HERE, JOINT, V3, require, save, sha
from detectors import restored
from history import AUTH, WIDTH, K


def features(d):
    def code(field):
        name = d[field].strip().lower()
        return 1 + V3[field].index(name) if name in V3[field] else 0

    f = np.zeros(WIDTH, np.float32)
    f[code("auth")] = f[AUTH + code("logon")] = 1
    f[-6:] = [
        not d["success"],
        d["source"] == d["destination"],
        np.log1p(d["count"]) / 5,
        np.log1p(d["bytes"]) / 15,
        d["tcp"],
        d["udp"],
    ]
    return f


def as_tensors(cases, events):
    x = np.empty((len(cases), WIDTH), np.float32)
    v = np.zeros((len(cases), 2, K, WIDTH + 2), np.float32)
    m = np.zeros((len(cases), 2, K), bool)
    for i, c in enumerate(cases):
        e = events[c["id"]]
        x[i] = features(e)
        for side, past in enumerate(c["history"]):
            require(len(past) <= K, "Unexpected history")
            for pos, msg in enumerate(past):
                h = events[msg["id"]]
                age = e["time"] - h["time"]
                require(age > 0, "Noncausal message")
                v[i, side, pos] = [*features(h), msg["role"], np.log1p(age) / np.log1p(86400)]
                m[i, side, pos] = True
    return tuple(map(torch.from_numpy, (x, v, m)))


@torch.inference_mode()
def predict(model, inputs):
    x, v, m = inputs
    output = {}
    for key in ("score", "noSource", "noDestination", "noFlow"):
        a, b, c = x.clone(), v.clone(), m.clone()
        if key == "noSource":
            c[:, 0] = False
        if key == "noDestination":
            c[:, 1] = False
        if key == "noFlow":
            a[:, -4:] = 0
            b[:, :, :, -6:-2] = 0
        output[key] = torch.sigmoid(model(a, b, c)).tolist()
    return [{k: output[k][i] for k in output} for i in range(len(x))]


def make(cache: Path, out: Path):
    torch.set_num_threads(2)
    scores = cache / "scores"
    originals = json.loads((HERE.parent / "atlas_joint" / "joint.json").read_bytes())
    merged = {}
    events = {}
    for d in range(21, 30):
        snapshot = json.loads((scores / f"events{d:02d}.json").read_bytes())
        require(not merged.keys() & snapshot["cases"].keys(), "Repeated example")
        merged.update(snapshot["cases"])
        for k, row in snapshot["events"].items():
            require(events.setdefault(k, row) == row, "Changed passive record")
    sample = originals["cases"]
    require({c["id"] for c in sample} == set(merged), "Missing case")
    cases = [
        dict(id=c["id"], tagged=c["tagged"], history=merged[c["id"]]["history"]) for c in sample
    ]
    for c in cases:
        k = c["id"]
        before = originals["events"][k]
        after = events[k]
        require(
            all(
                before[f] == after[f]
                for f in ("time", "count", "bytes", "source", "destination", "success")
            ),
            "Different anchor",
        )
        np.testing.assert_array_equal(features(before), features(after))
        events[k] = before
    prior = as_tensors(sample, originals["events"])
    full = as_tensors(cases, events)
    original = restored(JOINT / "joint-42.npz", originals["sha"])
    old_full = predict(original, full)
    info = json.loads((cache / "complete.json").read_bytes())
    digest = info["models"]["intact-joint-42"]["sha"]
    model = restored(out / "intact-joint-42.npz", digest)
    new_full = predict(model, full)
    new_sample = predict(model, prior)
    for i, c in enumerate(cases):
        key = c["id"]
        for arm, replay in [("thin", old_full), ("intact", new_full)]:
            require(
                abs(replay[i]["score"] - merged[key][arm]) < 1e-6, "Disagrees with streamed score"
            )
        c.update(thinFull=old_full[i], intactFull=new_full[i], intactSample=new_sample[i])
    result = json.loads((out / "summary.json").read_bytes())
    cutoff = result["models"]["intact-joint-42"]["census"]["rules"]["census"]
    weights = {k: v.detach().numpy().tolist() for k, v in model.state_dict().items()}
    save(
        out / "examples.json",
        dict(
            sha=digest,
            weights=weights,
            events=events,
            cases=cases,
            threshold=cutoff["threshold"],
            inclusive=cutoff["inclusive"],
            sampleHash=sha(HERE.parent / "atlas_joint" / "joint.json"),
        ),
    )
