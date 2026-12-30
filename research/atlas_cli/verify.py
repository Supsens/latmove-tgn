"""Read-only parity checks against independent saved browser and study exports."""

import argparse
import gzip
import json

from inference import (
    CONTINUOUS,
    HERE,
    MASKS,
    Invalid,
    Network,
    decision,
    load_model,
    parse,
    replay,
    require,
    sha,
)
from linkage import passive, rank

BROWSER_HASH = "149694b3b9bb4bd5df60892cce86465aec6581a3ae698c34f209ae945e07870a"
RESEARCH = HERE.parent
DEMO = RESEARCH.parent / "demo/atlas"


def pinned(path, digest):
    raw = path.read_bytes()
    require(sha(raw) == digest, f"Unexpected digest for {path.name}.")
    return raw


def fixture_check(model, local):
    reference = json.loads(pinned(HERE / "browser.json", BROWSER_HASH))
    if not local:
        for file, digest in reference["sources"].items():
            pinned(DEMO / file, digest)
    scores = []
    margins = []
    for name, expected in reference["fixtures"].items():
        data = pinned(HERE / f"fixtures/{name}.jsonl", expected["sha"])
        events = replay(parse(data), model)
        require(events.keys() == expected["cases"].keys(), "Changed record IDs.")
        for i, case in expected["cases"].items():
            for k, v in case.items():
                if k in MASKS:
                    scores.append(abs(events[i][k] - v))
                else:
                    require(events[i][k] == v, "Changed history, flow or alert.")
        rows = rank(passive(events), model)
        require(len(rows) == len(expected["paths"]), "Unexpected candidate count.")
        for a, b in zip(rows, expected["paths"], strict=True):
            require(
                a["steps"] == b["steps"] and a["seconds"] == b["seconds"], "Changed queue order."
            )
            margins.append(abs(a["margin"] - b["margin"]))
            for k, v in b["contributions"].items():
                require(abs(a["contributions"][k] - v) < 1e-12, "Changed Linkage contribution.")
    require(max(scores) < 1e-12 and max(margins) < 1e-12, "Browser fixture parity failure.")
    print(
        f"Node {reference['node']} fixtures: {len(scores)} scores and {len(margins)} paths"
        f", maximum absolute errors {max(scores):.4g} and {max(margins):.4g}"
    )


def reference_check(model, source, references, name):
    net = Network(model)
    errors = []
    changed = alerts = 0
    events = source["events"]
    cases = source["cases"]
    require(len(cases) == len(references) == 266, "Unexpected case count.")
    for case in cases:
        key = case["id"]
        target = references[key]
        actual = net.scores(events[key], case["history"], events)
        errors.extend(abs(actual[k] - target[k]) for k in MASKS)
        flag = decision(model, actual["score"])
        alerts += flag
        changed += flag != decision(model, target["score"])
    print(
        f"{name}: {len(errors)} scores, maximum absolute error {max(errors):.4g}, "
        f"{alerts}/{len(cases)} alerts, {changed} changed decisions"
    )
    require(max(errors) < 1e-5 and changed == 0, "Study parity failure.")


def decoder_check(model):
    root = RESEARCH / "atlas_decoder/results"
    raw = pinned(root / "ledger.json.gz", model["decoderHash"])
    expected = json.loads(gzip.decompress(raw))["v2"]["fits"]["42"]
    require(model["linkage"] == expected["models"]["linkage"], "Wrong decoder.")
    table = json.loads(pinned(DEMO / "log1p.json", model["logHash"]))
    require(model["log1p"] == table, "Wrong log table.")
    events = json.loads((root / "view.json").read_bytes())["fixtures"]["v2"]["events"]
    # The archival digest uses original category case and numeric record IDs.
    # The local browser bridge lowercases categories and uses local-* IDs.
    data = {
        int(k): dict(
            time=e["time"],
            source=e["from"],
            destination=e["to"],
            auth=e["protocol"],
            logon=e["logon"],
            success=e["success"],
        )
        for k, e in events.items()
    }
    ordered = [p["steps"] for p in rank(data, model)]
    digest = sha(json.dumps(ordered, separators=(",", ":")).encode("ascii"))
    require(digest == expected["orders"]["linkage"], "Changed archival path order.")
    print(f"Linkage v2 seed 42: all {len(ordered):,} candidate positions match")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--local", action="store_true", help="Check just the standalone CLI folder")
    modes.add_argument(
        "--continuous", action="store_true", help="Also verify optional continuous cases"
    )
    args = parser.parse_args()
    model = load_model()
    fixture_check(model, args.local)
    if args.local:
        return
    joint = json.loads(pinned(RESEARCH / "atlas_joint/joint.json", model["sampleHash"]))
    for k in ("weights", "auth", "logon", "sha", "threshold"):
        require(model[k] == joint[k], "Sample model mismatch.")
    reference_check(model, joint, {c["id"]: c for c in joint["cases"]}, "Sampled")
    decoder_check(model)
    if args.continuous:
        intact = load_model("continuous")
        other = json.loads(CONTINUOUS.read_bytes())
        for selected, source, k in (
            (model, other, "thinFull"),
            (intact, other, "intactFull"),
            (intact, joint, "intactSample"),
        ):
            reference_check(selected, source, {c["id"]: c[k] for c in other["cases"]}, k)


if __name__ == "__main__":
    try:
        main()
    except (Invalid, OSError) as error:
        raise SystemExit(f"Verification failed. {error}") from None
