"""Count RPC reference attrition after proposal, per-route representation and budget."""
from collections import defaultdict
import json
from pathlib import Path
import tempfile

import alibaba_rpc as base
import alibaba_followup as follow


def stages(path, read, published):
    with tempfile.TemporaryDirectory() as tempdir:
        work = Path(tempdir)
        passive = work / "passive.jsonl"
        with passive.open("w") as stream:
            for row in read(path):
                observed = base.observation(row)
                if observed:
                    stream.write(json.dumps(observed) + "\n")
        scores = work / "scores"
        base.replay.score(passive, scores, calibrated=True)
        seal = json.loads((scores / "seal.json").read_bytes())
        if seal != published["model_seal"]:
            raise ValueError("Independent replay seal mismatch")
        candidates = base.replay.read_csv(scores / "candidates.csv")
        queues = base.replay.read_csv(scores / "queues.csv")
    counts, truth, _ = base.reference(path, read)
    assert counts == published["reference_counts"]
    native = [r for r in candidates if r["arm"] == "native"]
    blocks = defaultdict(list)
    for row in native:
        blocks[row["block_id"]].append(row)
    for group in blocks.values():
        seen = set()
        for row in sorted(group, key=lambda r: (int(r["gap_ns"]), r["candidate_id"])):
            route = tuple(row[k] for k in ("source_host", "relay_host", "destination_host"))
            if route not in seen:
                seen.add(route)
                queues.append(dict(row, arm="shortest_gap", rank=len(seen)))
    def pairs(rows):
        return {(r["first_event_id"], r["terminal_event_id"]) for r in rows}

    proposed = len(truth & pairs(native))
    report = {}
    for arm in published["review"]:
        represented = [r for r in queues if r["arm"] == arm]
        matched = len(truth & pairs(represented))
        selected = len(truth & pairs(r for r in represented if int(r["rank"]) <= 5))
        assert selected == published["review"][arm]["hits"]
        report[arm] = dict(eligible=len(truth), proposed=proposed, represented=matched,
                           reviewed=selected, excluded_at_proposal=len(truth)-proposed,
                           excluded_at_route_representation=proposed-matched,
                           excluded_at_budget=matched-selected, all_route_representatives=len(represented))
    return report


def main():
    here = base.HERE
    later = here / "alibaba_12_first_mib.bin"
    original = here / "alibaba_first_mib.bin"
    prior = {r["traceid"] for r in base.rows(original)}
    def read_later(path):
        for row in base.rows(path, follow.SHA, "MSCallGraph_12.csv"):
            if row["traceid"] not in prior:
                row[""] = "MSCallGraph_12.csv:" + row[""]
                yield row
    result = {}
    for name, source, read, receipt in [
        ("0", original, base.rows, "alibaba_rpc.json"),
        ("12", later, read_later, "alibaba_followup.json"),
    ]:
        result[name] = stages(source, read, json.loads((here / receipt).read_bytes()))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
