"""Build the offline path explorer from sealed study outputs and passive observations."""
import argparse
import base64
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITION = ROOT / "delivery/observed-edition"
TEMPLATE = ROOT / "packaging/observed-edition"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def capture_data(root, suffix):
    capture = root / ("capture" + suffix)
    study = root / ("study" + suffix)
    summary = json.loads((study / "summary.json").read_bytes())
    blocks = json.loads((capture / "metadata.json").read_bytes())["blocks"]
    events = {row["event_id"]: str(row["timestamp_ns"])
              for row in map(json.loads, (capture / "passive.jsonl").read_bytes().splitlines())}
    cases = rows(study / "misses.csv")
    for case in cases:
        case["first_ns"] = events[case["first_event_id"]]
        case["terminal_ns"] = events[case["terminal_event_id"]]
    return dict(comparison=rows(study / "comparison.csv"), blocks=rows(study / "blocks.csv"), cases=cases,
                count=summary["reference_count"], events=summary["event_count"], timing=summary["timing"],
                duration=(blocks[-1]["end_ns"] - blocks[0]["start_ns"]) / 1e9)


def build(edition=EDITION, output=None):
    data = {name: capture_data(edition / "evidence", suffix) for name, suffix in (("confirm", "-confirm"), ("brief", ""), ("slow", "-slow"))}
    policy = ROOT / "research/journal_review_policy/results.json"
    archived = json.loads(policy.read_bytes())
    data["routeCaps"] = {arm: archived["policies"][arm] for arm in ("calibrated", "native")}
    replication = ROOT / "research/journal_replication/results/comparison.csv"
    if replication.is_file():
        data["replication"] = rows(replication)
    external = ROOT / "research/journal_external"
    stages = external / "alibaba_attrition.json"
    receipts = {"0": external / "alibaba_rpc.json", "12": external / "alibaba_followup.json"}
    if stages.is_file() and all(p.is_file() for p in receipts.values()):
        attrition = json.loads(stages.read_bytes())
        data["rpcTransfer"] = {}
        for shard, path in receipts.items():
            reviewed = json.loads(path.read_bytes())["review"]
            data["rpcTransfer"][shard] = {}
            for arm, stage in attrition[shard].items():
                if stage["reviewed"] != reviewed[arm]["hits"]:
                    raise ValueError(f"Conflicting RPC review counts for shard {shard}, {arm}")
                data["rpcTransfer"][shard][arm] = dict(**stage, reviews=reviewed[arm]["reviews"])
    windows = ROOT / "research/journal_windows_transfer/captures.csv"
    if windows.is_file():
        data["windowsAudit"] = rows(windows)
    lanl = edition / "evidence/lanl/summary.json"
    if lanl.is_file():
        data["lanl"] = json.loads(lanl.read_bytes())
    replay = edition / "evidence/lanl/replay_summary.json"
    if replay.is_file():
        data["replay"] = json.loads(replay.read_bytes())
    script = (TEMPLATE / "paths.js").read_text(encoding="utf8")
    page = (TEMPLATE / "paths.html").read_text(encoding="utf8")
    script_hash = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    result = page.replace("@@SCRIPT_HASH@@", script_hash).replace("@@DATA@@", payload).replace("@@SCRIPT@@", script)
    output = output or edition / "Tracepoint-Paths.html"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(result.encode())
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write the viewer to this path")
    print(build(output=parser.parse_args().out))
