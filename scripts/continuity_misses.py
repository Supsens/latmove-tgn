"""Trace the original missed prefixes through the archived model queues."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from latmove_tgn.datasets.authchain import AuthChainSpec, write_authchain_bundle
from scripts.phase3_prefix_study import atomic_id, save_csv


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "delivery/review-edition/Tracepoint-Score-Audit.zip"
OUT = ROOT / "delivery/continuity-edition/evidence"
CATEGORIES = ("exact", "unfinished_prefix", "other_within_incident", "same_background_chain",
              "different_scenarios")


def records(archive, name):
    return list(csv.DictReader(io.StringIO(archive.read(name).decode("utf-8"))))


def category(first, second, exact):
    if exact:
        return "exact"
    if first["scenario_id"] != second["scenario_id"]:
        return "different_scenarios"
    if not first["path_id"]:
        return "same_background_chain"
    if first["path_order"] == "1" and second["path_order"] == "2":
        return "unfinished_prefix"
    return "other_within_incident"


def run(out):
    summaries, compositions = [], []
    with ZipFile(ARCHIVE) as archive, TemporaryDirectory() as tmp:
        runs = json.loads(archive.read("replication_receipt.json"))["runs"]
        prior = records(archive, "prefix_budgets.csv")
        for receipt in runs:
            seed = receipt["seed"]
            if seed == 2027:
                continue
            folder = Path(tmp) / str(seed)
            spec = AuthChainSpec(seed=seed, benign_events=6000, benign_chain_fraction=0.40)
            write_authchain_bundle(folder, spec)
            raw = (folder / "authchain.csv").read_bytes()
            if hashlib.sha256(raw).hexdigest() != receipt["fixture_sha256"]:
                raise ValueError(f"Simulator fixture for {seed} differs from the archived run")
            events = {atomic_id("authchain-v2", r["event_id"]): r for r in
                      csv.DictReader(io.StringIO(raw.decode("utf-8")))}
            scored = records(archive, f"inputs/{seed}-scores.csv")
            refs = {(r["first_id"], r["second_id"]) for r in records(archive, f"inputs/{seed}-references.csv")}
            available = len(refs.intersection((r["first_id"], r["second_id"]) for r in scored))
            if len({r["shift"] for r in scored}) != 1:
                raise ValueError("Prior comparison specifies one shift per seed")
            for arm, field, original in [("history", "tree_score", "path_xgb"),
                                         ("graph", "graph_score", "path_xgb_plus_frozen_tgnn")]:
                queue = {}
                for row in sorted(scored, key=lambda r: (-float(r[field]), r["candidate_id"])):
                    queue.setdefault(row["route_id"], row)
                bins = Counter()
                categories = Counter()
                for rank, row in enumerate(queue.values(), 1):
                    pair = (row["first_id"], row["second_id"])
                    exact = pair in refs
                    if exact:
                        if rank <= 5:
                            bins["hits"] += 1
                        elif rank <= 10:
                            bins["rank_6_10"] += 1
                        elif rank <= 25:
                            bins["rank_11_25"] += 1
                        elif rank <= 50:
                            bins["rank_26_50"] += 1
                        else:
                            bins["rank_over_50"] += 1
                    if rank <= 5:
                        categories[category(events[pair[0]], events[pair[1]], exact)] += 1
                expected = next(r for r in prior if (r["seed"], r["arm"], r["budget"]) ==
                                (str(seed), original, "5"))
                if int(expected["hits"]) != bins["hits"] or categories["exact"] != bins["hits"]:
                    raise ValueError("Reconstructed queue disagrees with the reference edition")
                summaries.append(dict(seed=seed, arm=arm, references=len(refs), available=available,
                    representatives=sum(bins.values()), budget=5, reviewed=min(5, len(queue)),
                    **{k: bins[k] for k in ("hits","rank_6_10","rank_11_25","rank_26_50","rank_over_50")}))
                compositions.append(dict(seed=seed, arm=arm, **{k: categories[k] for k in CATEGORIES}))
    out.mkdir(parents=True, exist_ok=True)
    save_csv(out / "previous_misses.csv", summaries)
    save_csv(out / "previous_queue_composition.csv", compositions)
    for arm in ("history", "graph"):
        print(arm, {k: sum(r[k] for r in compositions if r["arm"] == arm) for k in CATEGORIES})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    run(parser.parse_args().out)
