"""Verify each event-pair review against original caller receipts, independently of model evaluation."""
import argparse
import csv
import hashlib
import io
import json
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

from scripts.observed_auth_capture import verify


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify_recording(recording, results):
    expected = json.loads((results/"provenance.json").read_bytes())
    policy = json.loads((results.parent/"protocol.json").read_bytes())
    truth, selections, targets = defaultdict(set), defaultdict(list), {}
    with ZipFile(recording) as packed, tempfile.TemporaryDirectory() as tmp:
        assert packed.testzip() is None
        assert json.loads(packed.read("design-seal.json")) == expected["design"]
        assert sha((results.parent/"protocol.json").read_bytes()) == expected["design"]["research/journal_replication/protocol.json"]
        assert sha(packed.read("passive.jsonl")) == expected["events"]
        assert sha(packed.read("references.jsonl")) == expected["references"]
        assert json.loads(packed.read("policy-seal.json")) == expected["scoring"]
        for name, digest in expected["scoring"].items():
            assert sha(packed.read("ledger/" + name)) == digest
        manifests = expected["capture_manifests"]
        assert len(manifests) == 16
        merged = []
        for batch, (folder, digest) in enumerate(sorted(manifests.items())):
            base = Path(tmp) / folder
            base.mkdir()
            for name in ("passive.jsonl", "receipts.jsonl", "metadata.json", "manifest.json"):
                (base/name).write_bytes(packed.read(folder+"/"+name))
            assert sha((base/"manifest.json").read_bytes()) == digest
            metadata = json.loads((base/"metadata.json").read_bytes())
            size = policy["blocks_per_batch"]
            cycle, position = divmod(batch, 4)
            design_cell = policy["cells"][policy["orders"][cycle][position]]
            assert [metadata["route_set"], metadata["pace"]] == design_cell
            assert metadata["seed"] == policy["seeds"][cycle]
            for obs in (base/"passive.jsonl").read_text().splitlines():
                event = json.loads(obs)
                event["block_id"] += batch*size
                merged.append(event)
            for receipt in verify(base):
                block = receipt["block_id"] + batch*size
                truth[block].add((receipt["first_event_id"], receipt["second_event_id"]))
                targets[block] = (cycle, position, *design_cell)
        assert [json.loads(line) for line in packed.read("passive.jsonl").splitlines()] == merged
        for name, is_secondary in (("queues.csv", False), ("all-occurrences.csv", True)):
            for row in csv.DictReader(io.StringIO(packed.read("ledger/"+name).decode())):
                if int(row["rank"]) <= policy["slots_per_block"] and row["arm"] in ("native", "calibrated"):
                    block = int(row["block_id"])
                    arm = "all-occurrences" if is_secondary else row["arm"]
                    selections[block, arm].append(row)

    cells = defaultdict(Counter)
    with (results/"blocks.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == len(selections) == 144 and len(truth) == 48
    for row in rows:
        block, arm = int(row["block_id"]), row["arm"]
        assert (int(row["cycle"]), int(row["position"]), row["routes"], row["pace"]) == targets[block]
        queue = selections[block, arm]
        visited = {(r["source_host"],r["relay_host"],r["destination_host"]) for r in queue}
        pairs = {(r["first_event_id"],r["terminal_event_id"]) for r in queue}
        metrics = dict(references=len(truth[block]), reviews=len(queue), hits=len(pairs & truth[block]),
                       routes_reviewed=len(visited))
        assert len(pairs) == len(queue) == 5 and metrics["references"] == 32
        assert metrics == {k: int(row[k]) for k in metrics}
        cells[row["routes"],row["pace"],arm].update(metrics)
    with (results/"comparison.csv").open(newline="") as f:
        published = list(csv.DictReader(f))
    assert len(published) == len(cells) == 12
    for row in published:
        counts = cells[row["routes"],row["pace"],row["arm"]]
        assert counts == {k:int(row[k]) for k in counts}
    print("Verified 16 capture manifests, 48 blocks, 1536 receipt-linked transactions and all 144 five-review queues.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    verify_recording(args.recording, args.results)
