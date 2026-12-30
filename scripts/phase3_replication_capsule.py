"""Export a standalone, derived-synthetic-only capsule for the matched prefix study."""
import argparse
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

from latmove_tgn.phase3 import candidates as c
from scripts import phase3_prefix_study as study

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "packaging/phase3-capsule"
DEFAULT = ROOT / "delivery/phase3/Tracepoint-Synthetic-Replication.zip"


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()


def matrix_bytes(**arrays):
    handle = BytesIO()
    np.savez(handle, **arrays)
    return handle.getvalue()


def build(out):
    import torch
    from scripts import multisite_training as fit

    torch.set_num_threads(2)
    source = {name: (TEMPLATE / name).read_bytes() for name in
              ("README.md", "replicate.py", "requirements.txt")}
    source["config.json"] = study.CONFIG.read_bytes()
    cfg = json.loads(source["config.json"])
    old_receipt_bytes = (study.DEST / "receipt.json").read_bytes()
    expected = json.loads(old_receipt_bytes)
    bundle = fit.OUT / "multi_source"
    if study.sha(bundle / "receipt.json") != expected["frozen_models_receipt_sha256"]:
        raise ValueError("Upstream score bundle changed")
    if study.sha(study.CONFIG) != expected["policy_sha256"]:
        raise ValueError("Prefix head study policy changed")
    models, vocabulary, _ = fit.restore(bundle)
    policy = c.Policy(beam=cfg["beam"], max_gap=cfg["gap_seconds"], max_hops=cfg["max_hops"])
    dev = study.read_split("authchain", cfg["development_sha256"], before=cfg["development_before"])
    _, _, (_, dx), pairs = study.prep(dev, "authchain", policy, models, vocabulary)
    dev_refs = study.truth(dev, set(cfg["training_families"]), "authchain")
    dy = np.array([pair in dev_refs for pair in pairs], dtype=np.uint8)
    source["development.npz"] = matrix_bytes(features=dx, labels=dy)

    # Use the same telemetry-only projection as the primary script.
    held = study.read_split("authchain-v2", cfg["evaluation_sha256"],
                            since=cfg["evaluation_from"], telemetry_only=True)
    edges, routes, (_, hx), keys = study.prep(held, "authchain-v2", policy, models, vocabulary)
    source["holdout.npz"] = matrix_bytes(
        features=hx, pairs=np.asarray(keys, dtype="S64"),
        ids=np.asarray([r.candidate_id for r in routes], dtype="S64"),
        routes=np.asarray([c.stable_hash(r.hosts) for r in routes], dtype="S64"),
        replay_cut=np.asarray([edges[r.indices[-1]].available_at for r in routes], dtype="<i4"),
    )
    refrows = study.read_split("authchain-v2", cfg["evaluation_sha256"], since=cfg["evaluation_from"])
    ref = study.truth(refrows, set(cfg["evaluation_families"]), "authchain-v2")
    stream = StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(("first_id", "second_id", "family"))
    writer.writerows((pair[0], pair[1], case[1]) for pair, case in sorted(ref.items()))
    source["holdout_refs.csv"] = stream.getvalue().encode()

    for filename in ("comparison.csv", "family_counts.csv"):
        source[f"expected/{filename}"] = (study.DEST / filename).read_bytes()
    source["expected/verification.json"] = json_bytes({k: expected[k] for k in (
        "prediction_and_queue_before_target_join_sha256", "prediction_sha256", "serialized_heads_sha256",
        "training_candidates", "training_positive_candidates", "candidate_prevalence")})
    fixture = ROOT / "data/scenarios/authchain-v2/authchain_manifest.json"
    source["manifest.json"] = json_bytes({
        "format": "tracepoint-synthetic-prefix-replication-v1",
        "scope": "retained features from the project AuthChain generator; only two path heads refit",
        "python": "3.11", "verified_platform": "Windows x64",
        "evaluation_end": json.loads(fixture.read_bytes())["end_time"],
        "dependencies": dict(row.split("==") for row in source["requirements.txt"].decode().splitlines()),
        "provenance": {
            "original_study_receipt_sha256": sha256(old_receipt_bytes).hexdigest(),
            "original_study_script_sha256": study.sha(Path(study.__file__)),
            "upstream_bundle_receipt_sha256": expected["frozen_models_receipt_sha256"],
            "generator_sha256": study.sha(Path(c.__file__)),
            "synthetic_fixture_sha256": expected["inputs_sha256"],
            "synthetic_development_seed": expected["training_seed"],
            "synthetic_evaluation_seed": expected["evaluation_seed"],
        },
        "sha256": {n: sha256(b).hexdigest() for n, b in source.items()},
    })
    target = BytesIO()
    with ZipFile(target, mode="w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for name, data in sorted(source.items()):
            entry = ZipInfo(filename=name, date_time=(2026, 11, 29, 0, 0, 0))
            entry.create_system = 0
            archive.writestr(entry, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    body = target.getvalue()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        if out.read_bytes() != body:
            raise FileExistsError(f"Existing capsule differs; choose another output: {out}")
    else:
        with out.open("xb") as file:
            file.write(body)
    print(f"{sha256(body).hexdigest()}  {out.name} ({len(body):,} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT)
    build(parser.parse_args().out)
