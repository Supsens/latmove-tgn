"""Refresh the paper's exact evidence inputs without altering a study's outputs."""

import argparse
import hashlib
import json
from pathlib import Path

HOME = Path(__file__).resolve().parent
EVIDENCE = HOME / "source" / "evidence"
ROOT = HOME.parents[1]
MANIFEST = EVIDENCE / "sources.json"
DIRECT = {
    "sensitivity_stream.json": "stream/summary.json",
    "sensitivity_route.json": "route/summary.json",
    "sensitivity_route.csv": "route/ledger.csv",
    "sensitivity_coverage.json": "joint/exposure/coverage.json",
    "sensitivity_stress.csv": "stress/results/summary.csv",
    "sensitivity_paired.csv": "stress/results/paired.csv",
    "ages_browser.json": "retention/mechanism/browser.json",
    "unraveled_retention.json": "unraveled/retention/results/summary.json",
    "ages_summary.csv": "retention/mechanism/summary.csv",
    "ages_contrasts.csv": "retention/mechanism/contrasts.csv",
}
READINGS = {
    "unraveled": "summary.json runs counts files cohorts",
    "static": "models negatives generator exposure",
    "novelty": "summary paired support rules stability",
    "decoder": "summary queues events diagnostics coefficients",
    "replication": "coverage means paired fits boundary",
    "exchange": "assignment stages",
    "retention": "runs history ages support summary.json",
    "external_history": "summary.json patterns",
}
CONTINUOUS = {
    "continuous": "summary.json run.json rank_ledger.json.gz",
    "factorial": "summary.json ledger.json.gz",
    "competition": "counts expected",
    "writes": "summary paired runs occupancy",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def retrieve(transformation, include_followup):
    for key, src in DIRECT.items():
        yield key, f"research/atlas_{src}"
    for label, names in transformation.items():
        for item in names.split():
            leaf = item if "." in item else item + ".csv"
            yield label + "_" + leaf, f"research/atlas_{label}/results/{leaf}"
    if include_followup:
        yield "continuous_parity.json", "research/atlas_continuous/parity.json"


def collect(include_followup=True):
    original = json.loads(MANIFEST.read_bytes())
    sources = {**READINGS, **(CONTINUOUS if include_followup else {})}
    for target, reference in retrieve(sources, include_followup):
        data = (ROOT / reference).read_bytes()
        if target in original and original[target]["source"] != reference:
            raise ValueError("Would overwrite input with different provenance: " + target)
        (EVIDENCE / target).write_bytes(data)
        original[target] = {"source": reference, "sha256": digest(data)}
    for target, entry in original.items():
        raw = (EVIDENCE / target).read_bytes()
        if digest(raw) != entry["sha256"]:
            raise ValueError("Digest mismatch in paper input " + target)
        src = ROOT / entry["source"]
        if src.is_file() and digest(src.read_bytes()) != entry["sha256"]:
            raise ValueError("Source differs from snapshot " + target)
    MANIFEST.write_bytes((json.dumps(original, sort_keys=True, indent=2) + "\n").encode())
    unknown = {p.name for p in EVIDENCE.iterdir() if p.is_file()} - set(original) - {MANIFEST.name}
    if unknown:
        raise ValueError(f"Untracked paper inputs {unknown}")
    print(f"Validated {len(original)} paper inputs")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--before-census", action="store_true")
    args = cli.parse_args()
    collect(not args.before_census)
