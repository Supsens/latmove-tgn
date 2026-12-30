"""Create the small offline PyTorch inference replay, with test labels held separately."""

import csv
import json

import numpy as np
import polars as pl
from train import FLOW, HERE, net, prepare, torch

OUT = HERE / "results"


def main():
    torch.set_num_threads(2)
    receipt = json.loads((OUT / "receipt.json").read_bytes())
    for path, sha in receipt["outputs"].items():
        if net.sha(OUT / path) != sha:
            raise ValueError(path)
    frame, vocab, enc, flow = prepare()
    enc.current[:, -4:] = flow
    name = "joint-42"
    with np.load(OUT / f"{name}.npz", allow_pickle=False) as values:
        weights = {k: v.tolist() for k, v in values.items()}
        model = net.TemporalNet(enc.current.shape[1])
        model.load_state_dict({k: torch.tensor(values[k]) for k in values.files})
    model.eval()
    rule = receipt["models"][name]["rule"]
    assert rule["threshold_semantics"] == "inclusive"
    cut = rule["threshold"]
    test = pl.read_parquet(OUT / "test.parquet")
    start = len(frame) - len(test)
    assert frame[start:]["event_id"].equals(test["event_id"])
    targets = np.arange(start, len(frame))
    scores = net.predict(model, enc, targets)
    np.testing.assert_array_equal(scores, test[name].to_numpy())
    # All flagged and all tagged events. Add the highest-scored flow-present rows.
    has_flow = flow[start:, 0] > 0
    labeled = test["label"].to_numpy().astype(bool)
    extra = np.flatnonzero(has_flow)[np.argsort(-scores[has_flow], kind="stable")[:20]]
    chosen = np.union1d(np.flatnonzero((scores >= cut) | labeled), extra)
    selected = chosen[np.argsort(-scores[chosen], kind="stable")]
    idx = selected + start
    inputs = net.tensors(enc, idx)
    current, msg, mask = inputs
    with torch.inference_mode():

        def predict(x, v, m):
            return torch.sigmoid(model(x, v, m)).numpy()

        no_src, no_dest = mask.clone(), mask.clone()
        no_src[:, 0] = False
        no_dest[:, 1] = False
        x, v = current.clone(), msg.clone()
        x[:, -4:] = 0
        v[:, :, :, -6:-2] = 0
        alternatives = {
            "noSource": predict(current, msg, no_src),
            "noDestination": predict(current, msg, no_dest),
            "noFlow": predict(x, v, mask),
        }
    events = {}

    def key(i):
        if i < 0:
            return None
        data = frame.row(int(i), named=True)
        ident = str(data["event_id"])
        if ident not in events:
            events[ident] = dict(
                id=ident,
                time=data["timestamp"],
                source=data["source_host"],
                destination=data["destination_host"],
                auth=data["authentication_type"],
                logon=data["logon_type"],
                success=data["success"],
                count=int(data[FLOW[0]]),
                bytes=int(data[FLOW[1]]),
                tcp=data[FLOW[2]],
                udp=data[FLOW[3]],
            )
        return ident

    cases = []
    for n, i in enumerate(idx):
        prior = [
            [dict(id=key(j), role=int(sign)) for j, sign in zip(ids, roles, strict=True) if j >= 0]
            for ids, roles in zip(enc.index[i], enc.role[i], strict=True)
        ]
        assert all(events[h["id"]]["time"] < enc.time[i] for side in prior for h in side)
        cases.append(
            dict(
                id=key(i),
                tagged=bool(labeled[i - start]),
                score=float(scores[i - start]),
                history=prior,
                **{label: float(p[n]) for label, p in alternatives.items()},
            )
        )
    with (OUT / "metrics.csv").open(encoding="utf8") as f:
        rows = [r for r in csv.DictReader(f) if r["split"] == "test"]
    data = dict(
        weights=weights,
        auth=vocab.auth,
        logon=vocab.logon,
        threshold=cut,
        events=events,
        cases=cases,
        runs=rows,
        sha=receipt["models"][name]["sha256"],
    )
    (HERE / "joint.json").write_bytes(
        json.dumps(data, allow_nan=False, separators=(",", ":")).encode()
    )
    print(
        f"{len(cases)} examples and {len(events)} distinct events. "
        f"Reproduced all {len(scores)} PyTorch scores."
    )


if __name__ == "__main__":
    main()
