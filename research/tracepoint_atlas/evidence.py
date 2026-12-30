"""Read the frozen ledgers and independently reconcile the laboratory receipts."""

import csv
import hashlib
import io
import json
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVIDENCE = ROOT / "delivery/observed-edition/evidence"
REPLICATION = ROOT / "research/journal_replication"
MODEL = ROOT / "artifacts/observed-edition"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
from scripts.observed_auth_capture import FILES, verify  # noqa: E402

PINS = {
    MODEL / "development-receipt.json": (
        "e0acb807a67f138e7e83c03fe2371d99b0cb5c7350d0b03c1990be58bde5d70d"
    ),
    EVIDENCE / "study-confirm/seal.json": (
        "733bb961b3ec7d279f8d4303fbb0b9ab93f7672acd41bc01e4bd97d4d8b9c329"
    ),
    EVIDENCE / "capture-confirm/manifest.json": (
        "2dcf0d2f84771b63735e1fe75bfc0fe4c665070aa80d5e506c74d01fd7853088"
    ),
    REPLICATION / "results/provenance.json": (
        "6500a6290de0d33f3c8a114e69c22f2caa97523b2c851ec1e33c19a6212b8cc7"
    ),
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def hashed(raw, expected):
    check(hashlib.sha256(raw).hexdigest() == expected, f"SHA-256 mismatch. Expected {expected}")
    return raw


def document(path):
    return json.loads(hashed(path.read_bytes(), PINS[path]))


def records(data):
    return [json.loads(line) for line in data.splitlines()]


def csv_rows(data):
    return csv.DictReader(io.StringIO(data.decode("utf-8"), newline=""))


def receipt_data(path, offset=0):
    # verify checks manifest hashes, request intervals, ordinals and endpoint identities.
    pairs = verify(path)
    events = records((path / "passive.jsonl").read_bytes())
    receipts = records((path / "receipts.jsonl").read_bytes())
    for row in events + receipts + pairs:
        row["block_id"] += offset
    return events, receipts, pairs


@dataclass
class Block:
    id: int
    capture: str
    cycle: int | None
    events: list
    candidates: list
    sealed: dict
    # Labels and receipts remain separate from the arguments of every scoring function.
    truth: set
    receipts: dict


def split(inputs, read, design, model_sha, repeats=False):
    events, receipts, pairs = inputs
    groups = {
        b: Block(b, name, cycle, [], [], defaultdict(list), set(), {})
        for b, (name, cycle) in design.items()
    }
    seal = json.loads(read("seal.json"))
    if repeats or design[0][0] == "holdout":
        check(seal["calibrated_sha256"] == model_sha, "Fitted model changed")
    check(seal["blocks"] == {str(b): 128 for b in design}, "Unexpected passive inventory")
    for e in events:
        groups[e["block_id"]].events.append(e)
    for r in receipts:
        groups[r["block_id"]].receipts[r["event_id"]] = r
    for p in pairs:
        groups[p["block_id"]].truth.add((p["first_event_id"], p["second_event_id"]))
    for row in csv_rows(hashed(read("candidates.csv"), seal["candidates_sha256"])):
        group = groups[int(row["block_id"])]
        if row["arm"] == "native":
            group.candidates.append(row)
        elif row["arm"] == "calibrated":
            original = group.candidates[len(group.sealed["fitted_scores"])]
            check(
                all(row[k] == v for k, v in original.items() if k not in ("arm", "model_score")),
                "Candidate inventory changed across methods",
            )
            group.sealed["fitted_scores"].append(float(row["model_score"]))
    for row in csv_rows(hashed(read("queues.csv"), seal["queues_sha256"])):
        if row["arm"] in ("native", "calibrated"):
            arm = "fitted" if row["arm"] == "calibrated" else "native"
            q = groups[int(row["block_id"])].sealed[arm]
            check(int(row["rank"]) == len(q) + 1, "Nonconsecutive sealed ranks")
            q.append(row["candidate_id"])
    if repeats:
        for row in csv_rows(read("all-occurrences.csv")):
            groups[int(row["block_id"])].sealed["repeats"].append(row["candidate_id"])
    for block in groups.values():
        validate(block)
    return list(groups.values())


def pair(row):
    return row["first_event_id"], row["terminal_event_id"]


def route(row):
    return row["source_host"], row["relay_host"], row["destination_host"]


def validate(block):
    events = {e["event_id"]: e for e in block.events}
    check(
        len(events) == len(block.receipts) == 128 and len(block.truth) == 32,
        "Broken receipt inventory",
    )
    seen = set()
    for row in block.candidates:
        a, b = (events[t] for t in pair(row))
        gap = b["timestamp_ns"] - a["timestamp_ns"]
        path = (a["source_host"], b["source_host"], b["destination_host"])
        check(
            a["outcome"] == b["outcome"] == "success"
            and gap == int(row["gap_ns"]) > 0
            and a["destination_host"] == b["source_host"]
            and len(set(path)) == 3
            and route(row) == path
            and pair(row) not in seen,
            "Invalid or duplicate candidate",
        )
        check(
            int(row["account_equal"]) == (a["principal"] == b["principal"]),
            "Inconsistent principal marker",
        )
        seen.add(pair(row))
    check(len({x["candidate_id"] for x in block.candidates}) == len(seen), "Duplicate ID")


def original(suffix, name, model_sha, dev=None):
    source = EVIDENCE / ("capture" + suffix)
    study = EVIDENCE / ("study" + suffix)
    if dev:
        hashed((source / "manifest.json").read_bytes(), dev["manifest_sha256"])
        seal = json.loads(hashed((study / "seal.json").read_bytes(), dev["seal_sha256"]))
    else:
        document(source / "manifest.json")
        seal = document(study / "seal.json")
    hashed((source / "passive.jsonl").read_bytes(), seal["events_sha256"])
    return split(
        receipt_data(source),
        lambda file: (study / file).read_bytes(),
        {b: (name, None) for b in range(12)},
        model_sha,
    )


def replication(model_sha):
    provenance = document(REPLICATION / "results/provenance.json")
    schedule = json.loads(
        hashed(
            (REPLICATION / "protocol.json").read_bytes(),
            provenance["design"]["research/journal_replication/protocol.json"],
        )
    )
    design = {}
    merged = ([], [], [])
    with ZipFile(REPLICATION / "recording.zip") as data, tempfile.TemporaryDirectory() as tmp:
        for batch in range(16):
            folder = f"batch-{batch:02}"
            path = Path(tmp) / folder
            path.mkdir()
            for name in (*FILES, "manifest.json"):
                (path / name).write_bytes(data.read(f"{folder}/{name}"))
            hashed((path / "manifest.json").read_bytes(), provenance["capture_manifests"][folder])
            metadata = json.loads((path / "metadata.json").read_bytes())
            cycle, position = divmod(batch, 4)
            routes, pace = schedule["cells"][schedule["orders"][cycle][position]]
            check(
                (metadata["route_set"], metadata["pace"], metadata["seed"])
                == (routes, pace, schedule["seeds"][cycle]),
                "Unplanned collection order",
            )
            cell = ("a" if routes == "primary" else "b") + (
                "-fast" if pace == "primary" else "-slow"
            )
            size = schedule["blocks_per_batch"]
            for n in range(size):
                design[batch * size + n] = cell, cycle
            for rows, source in zip(merged, receipt_data(path, batch * size), strict=True):
                rows.extend(source)
        for key, file, inventory in (
            ("events", "passive", merged[0]),
            ("references", "references", merged[2]),
        ):
            raw = hashed(data.read(file + ".jsonl"), provenance[key])
            check(records(raw) == inventory, f"Conflicting merged {file}")

        def read(filename):
            return hashed(data.read("ledger/" + filename), provenance["scoring"][filename])

        seal = json.loads(read("seal.json"))
        check(seal["events_sha256"] == provenance["events"], "Score ledger mismatch")
        return split(merged, read, design, model_sha, repeats=True)


def development():
    manifest = document(MODEL / "development-receipt.json")
    sha = manifest["model_sha256"]
    model = json.loads(hashed((MODEL / "path-model.json").read_bytes(), sha))
    blocks = []
    for group in manifest["cohorts"]:
        name = group["capture"]
        blocks.extend(original(name.removeprefix("capture"), name, sha, group))
    return blocks, sha, model


def evaluation(sha, development_blocks):
    test = original("-confirm", "holdout", sha) + replication(sha)
    ids = [e["event_id"] for b in [*development_blocks, *test] for e in b.events]
    check(len(ids) == len(set(ids)) == 84 * 128, "Repeated or missing records between cohorts")
    return test
