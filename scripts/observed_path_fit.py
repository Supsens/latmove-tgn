"""Fit the registered logistic path model on the two completed development captures."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json

import numpy as np

from scripts import observed_auth_replay as study

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ("frozen_continuity", "known_same_principal", "log1p_gap_seconds",
            "intervening_inbound", "intervening_outbound", "relative_gap",
            "principal_relay_departure_share")
MODEL_SHA = "ef4f3c479bc06d5b5713481335cb6b4ddde1ed398392f5517b9c305ed2226113"
MODEL = ROOT/"artifacts/observed-edition/path-model.json"


def features(observations, candidates):
    """Open interval counts; last eight positive relay intervals; all history is block-local."""
    inbound, outbound, incident = defaultdict(list), defaultdict(list), defaultdict(list)
    principal_times, relay_times = defaultdict(list), defaultdict(list)
    events = {r["event_id"]: r for r in observations}
    for r in sorted(observations, key=lambda x: x["timestamp_ns"]):
        if r["outcome"] != "success" or r["source_host"] == r["destination_host"]:
            continue
        t, src, dst = r["timestamp_ns"], r["source_host"], r["destination_host"]
        inbound[dst].append(t)
        outbound[src].append(t)
        for host in (src, dst):
            if not incident[host] or incident[host][-1] != t:
                incident[host].append(t)
        user = study.cm.account(r["principal"])
        if user is not None:
            principal_times[user].append(t)
            relay_times[user, src].append(t)

    def intervening(times, start, end):
        return bisect_left(times, end) - bisect_right(times, start)

    result = []
    for c in candidates:
        first, last = events[c["first_event_id"]], events[c["terminal_event_id"]]
        start, end = first["timestamp_ns"], last["timestamp_ns"]
        relay, user = last["source_host"], study.cm.account(last["principal"])
        gap = end - start
        if first["destination_host"] != relay or gap <= 0:
            raise ValueError("Expected strictly ordered relay proposal")
        times = incident[relay]
        stop = bisect_left(times, end)
        # Median prior (distinct-time) interval. No estimate at cold start gives zero.
        recent = times[max(0, stop-9):stop]
        median = np.median(np.diff(recent)) if len(recent) > 1 else 0
        total = bisect_left(principal_times[user], end)
        share = bisect_left(relay_times[user, relay], end) / total if total else 0.0
        result.append([float(c["frozen_score"]), int(c["account_equal"]), np.log1p(gap/study.NS),
                       intervening(inbound[relay],start,end), intervening(outbound[relay],start,end),
                       gap/median if median else 0.0, share])
    return np.asarray(result, dtype=np.float64).reshape(-1,len(FEATURES))


def probabilities(matrix, model):
    if tuple(model["features"]) != FEATURES or model.get("format") != "observed-auth-logistic-v1":
        raise ValueError("Unexpected fitted model schema")
    x = (matrix - np.asarray(model["mean"])) / np.asarray(model["scale"])
    z = x @ np.asarray(model["coefficients"]) + model["intercept"]
    return np.exp(-np.logaddexp(0., -z))


def fit(evidence, out):
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler
    from scripts.observed_auth_capture import verify

    if out.exists() or (out.parent/"development-receipt.json").exists():
        raise ValueError("Use a fresh fit destination")
    matrices, labels, receipts = [], [], []
    for suffix in ("", "-slow"):
        capture, ledger = evidence/("capture"+suffix), evidence/("study"+suffix)
        events, candidate_file = capture/"passive.jsonl", ledger/"candidates.csv"
        seal = json.loads((ledger/"seal.json").read_bytes())
        if seal["events_sha256"] != study.sha(events) or seal["candidates_sha256"] != study.sha(candidate_file):
            raise ValueError("Development inputs differ from the ranked study")
        truth = {(r["first_event_id"],r["second_event_id"]) for r in verify(capture)}
        groups = study.inputs(events)
        native = defaultdict(list)
        for row in study.read_csv(candidate_file):
            if row["arm"] == "native":
                native[int(row["block_id"])].append(row)
        counts = Counter()
        for b in sorted(groups):
            proposals = native[b]
            matrices.append(features(groups[b], proposals))
            target = [(p["first_event_id"], p["terminal_event_id"]) in truth for p in proposals]
            labels.extend(target)
            counts.update(proposals=len(proposals), positives=sum(target))
        receipts.append(dict(capture=capture.name, seal_sha256=study.sha(ledger/"seal.json"),
                             manifest_sha256=study.sha(capture/"manifest.json"), **counts))
    x, y = np.vstack(matrices), np.asarray(labels)
    scaler = StandardScaler().fit(x)
    estimator = LogisticRegression(C=1, class_weight="balanced", solver="lbfgs", max_iter=2000,
                                   tol=1e-9).fit(scaler.transform(x), y)
    model = dict(format="observed-auth-logistic-v1", features=FEATURES, mean=scaler.mean_.tolist(),
        scale=scaler.scale_.tolist(), coefficients=estimator.coef_[0].tolist(), intercept=float(estimator.intercept_[0]))
    np.testing.assert_allclose(probabilities(x,model), estimator.predict_proba(scaler.transform(x))[:,1],
                               rtol=1e-12, atol=1e-12)
    out.parent.mkdir(parents=True, exist_ok=True)
    study.write_json(out,model)
    study.write_json(out.parent/"development-receipt.json", dict(model_sha256=study.sha(out),
        cohorts=receipts, positives=int(y.sum()), negatives=int((~y).sum()), solver="lbfgs",
        scaling="StandardScaler fit on all native development proposals", class_weight="balanced", C=1,
        max_iter=2000, tol=1e-9, iterations=int(estimator.n_iter_[0]), tuning=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=ROOT/"delivery/observed-edition/evidence")
    parser.add_argument("--out", type=Path, default=MODEL)
    args = parser.parse_args()
    fit(args.evidence, args.out)

