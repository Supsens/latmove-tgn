"""Measure coverage and the effect of removing the feed at inference without refitting."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
import polars as pl
from train import HERE, SEEDS, net, prepare, torch


def tag_ranks(score, tagged):
    levels, counts = np.unique(score[tagged], return_counts=True)
    return [
        [int((score >= t).sum()), int(n)] for t, n in zip(levels[::-1], counts[::-1], strict=True)
    ]


def run(output):
    torch.set_num_threads(2)
    results = HERE / "results"
    receipt = json.loads((results / "receipt.json").read_bytes())
    for file, sha in receipt["outputs"].items():
        if net.sha(results / file) != sha:
            raise ValueError(file)
    frame, _, encoded, flow = prepare()
    # A present direct match for any of the eight unmasked messages is history exposure.
    direct = flow[:, 0] > 0
    assert np.all((flow != 0).any(axis=1) == direct)
    history = ((encoded.index >= 0) & direct[encoded.index]).any(axis=(1, 2))
    tagged = frame["label"].to_numpy().astype(bool)
    day = frame["timestamp"].to_numpy() // 86400
    intervals = [("train", 0, 100598), ("validation", 100598, 200650), ("test", 200650, len(frame))]
    coverage = []
    for name, start, end in intervals:
        for d in np.unique(day[start:end]):
            ids = np.flatnonzero(day[start:end] == d) + start
            m, h, y = direct[ids], history[ids], tagged[ids]
            coverage.append(
                dict(
                    split=name,
                    day=int(d),
                    rows=len(ids),
                    tags=int(y.sum()),
                    direct=int(m.sum()),
                    directTags=int((m & y).sum()),
                    historyOnly=int((h & ~m).sum()),
                    historyOnlyTags=int((h & ~m & y).sum()),
                )
            )
    test = pl.read_parquet(results / "test.parquet")
    ids = np.arange(len(frame) - len(test), len(frame))
    assert frame[ids]["event_id"].equals(test["event_id"])
    assert not encoded.current[:, -4:].any()
    labels = tagged[ids]
    exposed = (direct | history)[ids]
    ix = np.flatnonzero(exposed)
    assert not labels[ix].any()
    pairs, ranks = {}, {}
    for seed in SEEDS:
        key = f"joint-{seed}"
        with np.load(results / f"{key}.npz", allow_pickle=False) as values:
            model = net.TemporalNet(encoded.current.shape[1])
            model.load_state_dict({k: torch.tensor(values[k]) for k in values.files})
        masked = net.predict(model, encoded, ids)
        encoded.current[:, -4:] = flow
        original = net.predict(model, encoded, ids)
        encoded.current[:, -4:] = 0
        np.testing.assert_array_equal(original, test[key].to_numpy())
        np.testing.assert_array_equal(original[~exposed], masked[~exposed])
        pairs[key] = [original[ix].tolist(), masked[ix].tolist()]
        ranks[key] = [tag_ranks(s, labels) for s in [original, masked]]
    from verify_exposure import summarize

    ledger = dict(ids=test["event_id"].to_numpy()[ix].tolist(), pairs=pairs, ranks=ranks)
    output.mkdir(parents=True, exist_ok=True)
    binary = gzip.compress(json.dumps(ledger, separators=(",", ":")).encode(), mtime=0)
    (output / "exposed.json.gz").write_bytes(binary)
    summary = summarize(ledger, receipt)
    report = dict(coverage=coverage, summary=summary, sha=net.sha(output / "exposed.json.gz"))
    (output / "coverage.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "exposure")
    run(parser.parse_args().out)
