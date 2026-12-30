"""Frozen top-five review of a deterministic byte prefix of Alibaba v2021 RPC telemetry."""
import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
import re
import sys
import tempfile
import urllib.request
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from scripts import observed_auth_replay as replay

URL = "https://aliopentrace.oss-cn-beijing.aliyuncs.com/v2021MicroservicesTraces/MSCallGraph/MSCallGraph_0.tar.gz"
DIGEST = "1048a22c4982e63789eeb826c6ac74e851e1417bc955254f83088ac4a0455b7f"
KEY = re.compile(r"[a-f0-9]{64}")


def rows(path, digest=DIGEST, member="MSCallGraph_0.csv"):
    data = path.read_bytes()
    if len(data) != 1048576 or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Unexpected source prefix")
    raw = zlib.decompressobj(31).decompress(data)
    assert raw[:100].split(b"\x00", 1)[0] == member.encode("ascii")
    return csv.DictReader(io.StringIO(raw[512:raw.rfind(b"\n")].decode()))


def observation(row):
    if (row["rpctype"] != "rpc" or int(row["rt"]) <= 0 or
            not all(KEY.fullmatch(row[f]) for f in ("um", "dm")) or row["um"] == row["dm"]):
        return None
    tick = int(row["timestamp"])
    # Hash source ordinal so the event ID exposes no trace grouping to the ranker.
    ident = hashlib.sha256(("ali-v1-" + row[""]).encode("ascii")).hexdigest()
    return dict(event_id=ident, block_id=tick // 30000, timestamp_ns=tick * 1000000,
                source_host=row["um"], destination_host=row["dm"], principal=None,
                outcome="success", authentication_type="Unknown")


def reference(path, read=rows):
    keys = defaultdict(list)
    for raw in read(path):
        event = observation(raw)
        if event:
            keys[raw["traceid"], raw["rpcid"]].append(event)
    counts = Counter()
    truth = set()
    for (trace, rpc), children in keys.items():
        counts["admitted_call_keys"] += 1
        if len(children) != 1 or "." not in rpc:
            counts["duplicate_child_key_or_root"] += 1
            continue
        parents = keys.get((trace, rpc.rsplit(".", 1)[0]), [])
        if len(parents) != 1:
            counts["absent_or_nonunique_parent"] += 1
            continue
        p, c = parents[0], children[0]
        counts["unique_publisher_links"] += 1
        if p["destination_host"] != c["source_host"]:
            counts["different_relay"] += 1
        elif p["source_host"] == c["destination_host"]:
            counts["return_to_source"] += 1
        elif p["block_id"] != c["block_id"]:
            counts["cross_block"] += 1
        elif p["timestamp_ns"] >= c["timestamp_ns"]:
            counts["timestamp_tie" if p["timestamp_ns"] == c["timestamp_ns"] else "reversed_time"] += 1
        else:
            truth.add((p["event_id"], c["event_id"]))
    counts["eligible_unique_links"] = len(truth)
    known = {r["event_id"]: key for key, group in keys.items() for r in group}
    return counts, truth, known


def run(path, directory, read=rows, source_url=URL, digest=DIGEST):
    passive = directory / "observed.jsonl"
    totals = Counter()
    with passive.open("w") as stream:
        for raw in read(path):
            totals["source_rows"] += 1
            event = observation(raw)
            if event:
                totals["admitted_rows"] += 1
                stream.write(json.dumps(event) + "\n")
    stage = directory / "scores"
    replay.score(passive, stage, calibrated=True)
    seal = json.loads((stage / "seal.json").read_bytes())
    for filename, field in [("queues.csv", "queues"), ("candidates.csv", "candidates")]:
        assert replay.sha(stage / filename) == seal[field + "_sha256"]
    counts, truth, known = reference(path, read)
    def pair(r):
        return r["first_event_id"], r["terminal_event_id"]
    candidates = [r for r in replay.read_csv(stage / "candidates.csv") if r["arm"] == "native"]
    queues = replay.read_csv(stage / "queues.csv")
    proposed = set(map(pair, candidates))
    for arm in ("native", "calibrated"):
        assert all(pair(r) in proposed for r in queues if r["arm"] == arm)
    by_block = defaultdict(list)
    for row in candidates:
        by_block[int(row["block_id"])].append(row)
    gap_queue = []
    for block, group in sorted(by_block.items()):
        seen = set()
        for row in sorted(group, key=lambda r: (int(r["gap_ns"]), r["candidate_id"])):
            route = row["source_host"], row["relay_host"], row["destination_host"]
            if route not in seen:
                seen.add(route)
                gap_queue.append(dict(row, rank=len(seen), arm="shortest_gap"))
            if len(seen) == 5:
                break
    queues.extend(gap_queue)
    stats = {}
    for arm in ("native", "calibrated", "shortest_gap"):
        top = [r for r in queues if r["arm"] == arm and int(r["rank"]) <= 5]
        block_ids = sorted(set(int(r["block_id"]) for r in top))
        unresolved = 0
        for row in top:
            p, c = pair(row)
            pt, pr = known[p]
            ct, cr = known[c]
            if pt == ct and "." in cr and pr == cr.rsplit(".", 1)[0] and (p, c) not in truth:
                unresolved += 1
        stats[arm] = dict(ambiguous_same_parent_keys=unresolved, reviews=len(top), hits=sum(pair(r) in truth for r in top),
                          hits_by_block=[sum(pair(r) in truth for r in top if int(r["block_id"]) == b)
                                         for b in block_ids], blocks=block_ids)
    return dict(source=source_url, prefix_sha256=digest, **totals, reference_counts=dict(counts),
                model_seal=seal, unique_proposals=len(proposed), proposed_reference_links=len(truth & proposed),
                review=stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    source = HERE / "alibaba_first_mib.bin"
    if args.download:
        request = urllib.request.Request(URL, headers={"Range":"bytes=0-1048575"})
        with urllib.request.urlopen(request, timeout=45) as response:
            blob = response.read(1048577)
        if hashlib.sha256(blob).hexdigest() != DIGEST:
            raise ValueError("Unexpected download checksum")
        source.write_bytes(blob)
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(run(source, Path(tmp)), indent=2))


