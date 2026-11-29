"""Rank two-hop authentication leads from one site's normalized passive JSONL replay."""
import argparse
from collections import Counter, defaultdict
import ctypes
import json
import os
from pathlib import Path
import sys

import numpy as np
import torch

from latmove_tgn.phase3 import candidates as c
from scripts import continuity_model as cm
try:
    from shadow_runtime import network
except ModuleNotFoundError:
    from results_final_delivery.supervised_temporal_shadow import network

ROOT = Path(__file__).resolve().parents[1]
TREES = ROOT / "artifacts/continuity-edition/replay-trees.json"
TREE_SHA = "dfff71f740bee21b42f9c5dc75eb95ec91c1e4486470bfd3986783296989aa6c"
UPSTREAM = ROOT / "artifacts/continuity-edition/event-model"
if not UPSTREAM.is_dir():
    UPSTREAM = ROOT / "results_final_delivery/multisite_fit_v1/multi_source"
EXAMPLE = ROOT / "artifacts/continuity-edition/example.jsonl"
MAX_EVENTS, MAX_SHIFT_EVENTS, MAX_SHIFTS = 50000, 12000, 64
MAX_BYTES, MAX_LINE, MAX_PAIR_CHECKS = 16*1024*1024, 8192, 2000000


class NumericBooster:
    """Evaluate registered scalar numeric gbtrees using float32 XGBoost arithmetic."""
    def __init__(self, data):
        self.width = data["features"]
        self.trees = [(np.asarray(l, np.int32), np.asarray(r, np.int32), np.asarray(f, np.int32),
                       np.asarray(w, np.float32), np.asarray(d, bool)) for l,r,f,w,d in data["trees"]]
        self.lib = ctypes.CDLL("ucrtbase" if os.name == "nt" else (None if sys.platform == "darwin" else "libm.so.6"))
        for fn in ("expf","logf"):
            method = getattr(self.lib,fn)
            method.argtypes, method.restype = [ctypes.c_float], ctypes.c_float
        odds = np.float32(1) / np.float32(data["base_score"]) - np.float32(1)
        self.base = np.float32(-self.lib.logf(odds))

    def predict(self, data):
        x = np.asarray(data, dtype=np.float32)
        if x.ndim != 2 or x.shape[1] != self.width:
            raise ValueError("Frozen tree feature width differs")
        margin = np.full(len(x), self.base, dtype=np.float32)
        for left, right, feature, weight, default_left in self.trees:
            nodes = np.zeros(len(x), dtype=np.int32)
            active = np.flatnonzero(left[nodes] >= 0)
            while len(active):
                current = nodes[active]
                value = x[active, feature[current]]
                go_left = np.where(np.isnan(value), default_left[current], value < weight[current])
                nodes[active] = np.where(go_left, left[current], right[current])
                active = active[left[nodes[active]] >= 0]
            margin += weight[nodes]
        unique, inverse = np.unique(margin, return_inverse=True)
        exponential = np.asarray([self.lib.expf(-v) for v in unique], np.float32)
        return (np.float32(1) / (np.float32(1) + exponential))[inverse]


class FrozenModel:
    def __init__(self):
        torch.set_num_threads(2)
        if network.sha(TREES) != TREE_SHA:
            raise ValueError("Frozen tree export checksum differs")
        data = json.loads(TREES.read_bytes())
        if network.sha(UPSTREAM / "receipt.json") != data["event_bundle_sha256"]:
            raise ValueError("Unexpected upstream model receipt")
        meta = json.loads((UPSTREAM / "receipt.json").read_bytes())
        self.vocab = network.Vocabulary(tuple(meta["vocab"]["auth"]), tuple(meta["vocab"]["logon"]))
        self.trees = {arm:NumericBooster(tree) for arm,tree in data["models"].items()}
        self.nets = []
        for seed in (42,43,44):
            name = f"tgnn-{seed}.npz"
            if network.sha(UPSTREAM/name) != meta["files"][name]:
                raise ValueError("Frozen graph weights checksum differs")
            m = network.TemporalNet(self.vocab.width, True)
            with np.load(UPSTREAM/name, allow_pickle=False) as weights:
                m.load_state_dict({k:torch.from_numpy(weights[k]) for k in m.state_dict()})
            self.nets.append(m.eval())

    def event_scores(self, frame):
        enc = network.encode(frame.select(network.FIELDS), self.vocab)
        ids = np.arange(len(frame))
        graph = np.mean([network.predict(net,enc,ids) for net in self.nets], axis=0)
        history = []
        for start in range(0,len(ids),2048):
            x, msg, mask = enc.gather(ids[start:start+2048])
            features = np.concatenate((x,(msg.sum(2)/network.K).reshape(len(x),-1),
                                       mask.mean(2).astype(np.float32)),axis=1)
            history.append(self.trees["event"].predict(features))
        return {"tgnn":graph, "history_xgb":np.concatenate(history)}


def checked_string(value, field):
    if not isinstance(value,str) or not value.strip() or len(value)>256:
        raise ValueError(f"{field} requires a nonempty string of at most 256 characters")
    return value


def read_input(path, site):
    checked_string(site,"site")
    groups, seen = defaultdict(list), set()
    allowed = set(cm.FIELDS) | {"site"}
    total = 0
    with path.open("rb") as stream:
        while line := stream.readline(MAX_LINE + 1):
            total += len(line)
            if len(line)>MAX_LINE or total>MAX_BYTES:
                raise ValueError("Replay exceeds line or total byte limit")
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if not isinstance(row,dict) or set(row)-allowed:
                    raise ValueError("Only normalized passive fields and optional site are accepted")
                if row.get("site",site)!=site:
                    raise ValueError("Every observation must match the single requested site")
                eid = row["event_id"]
                if type(eid) is int:
                    eid = str(eid)
                row["event_id"] = checked_string(eid,"event_id")
                if eid in seen:
                    raise ValueError("Repeated event_id")
                seen.add(eid)
                t = row["timestamp"]
                if type(t) is not int or not 0 <= t < 2**53:
                    raise ValueError("timestamp requires nonnegative integer seconds below 2^53")
                for field in ("source_host","destination_host","authentication_type","logon_type"):
                    checked_string(row[field], field)
                if type(row["success"]) not in (bool,int) or row["success"] not in (0,1):
                    raise ValueError("success requires a boolean or integer 0 or 1")
                if row.get("source_user") is not None and (not isinstance(row["source_user"],str) or len(row["source_user"])>256):
                    raise ValueError("source_user requires a string or null")
                groups[t//c.SHIFT*c.SHIFT].append(row)
                if len(seen)>MAX_EVENTS or len(groups)>MAX_SHIFTS or len(groups[t//c.SHIFT*c.SHIFT])>MAX_SHIFT_EVENTS:
                    raise ValueError("Replay exceeds event or shift limits")
            except (KeyError,ValueError) as exc:
                raise ValueError(f"Invalid observation near byte {total}: {exc}") from exc
    if not seen:
        raise ValueError("Replay is empty")
    return groups


def check_work(rows):
    counts = Counter(r["destination_host"] for r in rows if r["success"] and r["source_host"]!=r["destination_host"])
    upper = sum(counts[r["source_host"]] for r in rows if r["success"] and r["source_host"]!=r["destination_host"])
    if upper > MAX_PAIR_CHECKS:
        raise ValueError("Too many potential predecessor comparisons in this shift; supply a smaller replay")


def replay(path, site="local", budget=5):
    if not 1 <= budget <= 50:
        raise ValueError("budget must be between 1 and 50 distinct routes")
    groups = read_input(path,site)
    for rows in groups.values():
        check_work(rows)
    frozen = FrozenModel()
    shifts = []
    for shift,rows in sorted(groups.items()):
        edges, paths, matrices, _ = cm.prepare_with_scorer(rows,site,c.Policy(beam=32,max_hops=2),frozen.event_scores)
        raw = {cm.original.atomic_id(site,r["event_id"]):r for r in rows}
        by_id = {p.candidate_id:i for i,p in enumerate(paths)}
        arms = {}
        for arm in cm.ARM_NAMES:
            scores = frozen.trees[arm].predict(matrices[arm])
            ranked = c.rank_candidates(edges,paths,scores,[shift],budget)
            cases = []
            for item in ranked.ranked[:budget]:
                a,b = item.path.indices
                fields = cm.FEATURE_NAMES["continuity"][len(cm.GRAPH):]
                values = matrices["continuity"][by_id[item.path.candidate_id],len(cm.GRAPH):]
                cases.append(dict(rank=item.rank, score=item.score, candidate_id=item.path.candidate_id,
                                  first_event_id=raw[edges[a].event_id]["event_id"], terminal_event_id=raw[edges[b].event_id]["event_id"],
                                  hosts=item.path.hosts, first_timestamp=edges[a].observed_at, terminal_timestamp=edges[b].observed_at,
                                  observed_features={k:bool(v) for k,v in zip(fields,values,strict=True)}))
            arms[arm] = dict(workload=ranked.workload[0], cases=cases)
        shifts.append(dict(start=shift,events=len(rows),candidates=len(paths),arms=arms))
    return dict(format="tracepoint-continuity-replay-v1", site=site,budget=budget,tree_export_sha256=TREE_SHA,
                event_count=sum(map(len,groups.values())),state="cold at each aligned eight-hour shift",shifts=shifts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path,nargs="?",default=EXAMPLE)
    parser.add_argument("--site", default="local")
    parser.add_argument("--out",type=Path,help="Create a new output JSON file (default: stdout)")
    parser.add_argument("--budget",type=int,default=5)
    args=parser.parse_args()
    try:
        results = replay(args.input,args.site,args.budget)
        output = json.dumps(results, indent=2, allow_nan=False)+"\n"
        if args.out:
            with args.out.open("x",encoding="utf8",newline="\n") as stream:
                stream.write(output)
        else:
            sys.stdout.write(output)
    except (ValueError,OSError) as exc:
        parser.exit(2, f"Replay failed: {exc}\n")


if __name__ == "__main__":
    main()
