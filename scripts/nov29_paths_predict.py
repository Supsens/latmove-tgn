"""Generate and seal Phase 3 path proposals from frozen label-free event scores."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from latmove_tgn.phase3 import candidates as c

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results_final_delivery/blind_multihost_v1"
METHOD = ROOT / "docs/phase3/path-method.md"
METHOD_SHA = "9bdba8b132e0d736ea2cbba207736245ec42bf0a8a953b5dc082e7e1dcb7835a"
MODEL_RECEIPT_SHA = "cb391c53052fadfeb568132ac510b7784348867347bb6a7be802c6ad82e070ef"
GENERATOR = Path(c.__file__)
ARMS = ("pair_rarity", "history_xgb", "tgnn", "tgnn_xgb_stack")
OUT = ROOT / "results_final_delivery/phase3_paths/prediction"
POLICY = c.Policy()
PICO_START = int(datetime(2019, 7, 19, tzinfo=timezone.utc).timestamp())
PICO_SHIFTS = tuple(range(PICO_START, PICO_START + 3 * 86400, c.SHIFT))
DATASETS = {
    "picodomain": dict(grade="public_host_time_auth", site="picodomain", shifts=PICO_SHIFTS,
                      range=(PICO_START, PICO_START + 3 * 86400),
                      prediction_sha="8201df095b8332a3ffdf695b60c6b15b0def78e2687101b3dbd9720c2cc22b96",
                      event_sha="525c5299ee300a9c8f53c10e23c2c3f650defa838c180625eec843d6b042f404"),
    "picodomain_transport": dict(grade="public_host_time_tcp_only", site="picodomain", shifts=PICO_SHIFTS,
                                range=(PICO_START, PICO_START + 3 * 86400),
                                prediction_sha="8fb0f5ef0b52cb4b7fbef368054f57fea25b546dd616eda81f9e3ace9b249a13",
                                event_sha="a27825fdd871ad0d32cd481c985be58d89d6d7de0fc8bb71bd5d9e6d381cc2a9"),
    "authchain_v2_control": dict(grade="synthetic_event_id", site="authchain-v2", shifts=(144000,),
                                 range=(147600, 172800),
                                 prediction_sha="3b4304210fe739183dbd455c2e6f68bcd631f97aa2b6f7ab0e03cbb0426574d5",
                                 event_sha="1b62843e8d654392d82739aea556ac40eed45cb4f392fb2f589502a93e4ee5e3"),
}


def pack(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def sha_bytes(value):
    return sha256(value).hexdigest()


def file_sha(path):
    return sha_bytes(path.read_bytes())


def read_json(path):
    return json.loads(path.read_bytes())


def write_csv(path, rows):
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def load_events(name, archive=ARCHIVE):
    import polars as pl

    config = DATASETS[name]
    src = Path(archive) / name
    eventfile, receiptfile = src / "event_scores.parquet", src / "prediction_receipt.json"
    if file_sha(eventfile) != config["event_sha"] or file_sha(receiptfile) != config["prediction_sha"]:
        raise ValueError(f"Frozen event source changed: {name}")
    receipt = read_json(receiptfile)
    if receipt["model_receipt_sha256"] != MODEL_RECEIPT_SHA:
        raise ValueError("Unexpected event-model provenance")
    frame = pl.read_parquet(eventfile)
    start, end = config["range"]
    transport = name == "picodomain_transport"
    edges = []
    for event_id, timestamp, src, dst, success in frame.select(
            "event_id", "timestamp", "source_host", "destination_host", "success").iter_rows():
        if not start <= timestamp < end:
            raise ValueError(f"Observation outside locked archive span: {name}")
        kind = ("tcp_completed" if transport else "auth_success") if success else "failed_auth"
        # TCP timestamp is legacy ceil(start+duration); neither archive has
        # separately verified collection/availability clocks.
        edges.append(c.Edge(config["site"], event_id, src, dst, timestamp, timestamp, kind))
    if len(edges) != receipt["events"]:
        raise ValueError(f"Frozen event counts changed: {name}")
    return frame, edges


def predict(name, out, archive=ARCHIVE):
    import polars as pl

    if file_sha(METHOD) != METHOD_SHA:
        raise ValueError("The locked exploratory method has changed")
    frame, edges = load_events(name, archive)
    inventory = c.propose(edges, POLICY)
    paths = inventory.paths
    rows = [(list(p.indices), list(p.hosts), p.candidate_id, edges[p.indices[-1]].available_at,
             [edges[i].kind for i in p.indices], [edges[i].event_id for i in p.indices]) for p in paths]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pl.DataFrame(rows, schema={"indices": pl.List(pl.Int64), "hosts": pl.List(pl.String),
                 "candidate_id": pl.String, "replay_cut": pl.Int64, "edge_grades": pl.List(pl.String),
                 "event_ids": pl.List(pl.String)}, orient="row").write_parquet(out / "candidates.parquet")
    rankings = {}
    indices = {p.candidate_id: i for i, p in enumerate(paths)}
    for arm in ARMS:
        scores = c.rarity_scores(edges) if arm == "pair_rarity" else frame[arm].to_list()
        ranking = c.rank_paths(edges, paths, scores, DATASETS[name]["shifts"])
        rankings[arm] = {"workload": ranking.workload,
                         "routes": [{"index": indices[r.path.candidate_id], "score": r.score,
                                     "rank": r.rank, "shift_start": r.shift_start, "reviewed": r.reviewed}
                                    for r in ranking.ranked]}
    (out / "rankings.json").write_bytes(pack(rankings))
    receipt = {"dataset": name, "grade": DATASETS[name]["grade"], "evaluation_role": "exploratory",
               "event_scores_sha256": DATASETS[name]["event_sha"], "model_receipt_sha256": MODEL_RECEIPT_SHA,
               "source_prediction_receipt_sha256": DATASETS[name]["prediction_sha"],
               "method_sha256": METHOD_SHA, "generator_sha256": file_sha(GENERATOR),
               "predictor_sha256": file_sha(Path(__file__)), "events": len(edges),
               "eligible_events": sum(e.eligible for e in edges), "candidates": len(paths),
               "availability_verified": False, "max_case_reviews_per_shift": 5,
               "search": {"attempted_by_length": inventory.attempted,
                          "retained_by_length": inventory.retained, "pruned_by_length": inventory.pruned},
               "files": {n: file_sha(out / n) for n in ("candidates.parquet", "rankings.json")}}
    (out / "prediction_receipt.json").write_bytes(pack(receipt))
    return receipt


def verify(out, name, archive=ARCHIVE):
    out = Path(out)
    receipt = read_json(out / "prediction_receipt.json")
    if (file_sha(METHOD) != METHOD_SHA or receipt["method_sha256"] != METHOD_SHA
            or receipt["dataset"] != name or receipt["event_scores_sha256"] != DATASETS[name]["event_sha"]
            or receipt["model_receipt_sha256"] != MODEL_RECEIPT_SHA
            or receipt["source_prediction_receipt_sha256"] != DATASETS[name]["prediction_sha"]
            or receipt["generator_sha256"] != file_sha(GENERATOR)
            or receipt["predictor_sha256"] != file_sha(Path(__file__))) :
        raise ValueError(f"Prediction provenance mismatch: {name}")
    for filename in ("candidates.parquet", "rankings.json"):
        if file_sha(out / filename) != receipt["files"][filename]:
            raise ValueError(f"Prediction file digest mismatch: {filename}")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    for name in DATASETS:
        receipt = predict(name, args.out / name)
        print(name, "events/eligible/candidates", receipt["events"], receipt["eligible_events"],
              receipt["candidates"], flush=True)


if __name__ == "__main__":
    main()
