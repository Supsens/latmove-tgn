"""Refit the static control on the two archived fixtures, changing negative sampling only."""

import argparse
import gzip
import json
import platform
import random
import sys
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from latmove_tgn.datasets import authchain  # noqa: E402
from latmove_tgn.models import graphsage  # noqa: E402
from research.atlas_families import replay  # noqa: E402
from research.atlas_static import verify  # noqa: E402


def refit(cohorts, ids, seed, arm, archived):
    """Use the existing benchmark fit, initialization, validation and decoding."""
    original = graphsage._static_negative_pairs
    captured = {}

    def draw(edges, nodes):
        if arm == "first_directed":
            pairs = original(edges, nodes)
        else:
            rng = random.Random(seed)
            seen = set(edges)
            if arm.endswith("_symmetric"):
                seen.update((v, u) for u, v in edges)
            pools = {u: [v for v in nodes if u != v and (u, v) not in seen] for u in nodes}
            pick = rng.choice if arm.startswith("uniform_") else lambda a: a[0]
            pairs = tuple((u, pick(pools[u])) for u, _ in edges)
        replay.check(len(pairs) == len(edges), "Missing negatives")
        captured["negatives"] = verify.digest_pairs(pairs)
        return pairs

    # Scope the replacement to this fit and restore it even if fitting fails.
    with patch.object(graphsage, "_static_negative_pairs", draw):
        fit, rule = replay.baseline("graphsage", seed, cohorts[replay.FAMILIES[0]])
    captured["validation"] = fit(cohorts[replay.FAMILIES[0]].validation).tolist()
    captured["rule"] = asdict(rule)
    captured["families"] = {}
    for family, data in cohorts.items():
        scores = fit(data.test)
        alerts = replay.apply_alert_threshold(scores, rule)
        paths = replay.emitted(data, ids, scores, alerts, rule)
        if arm == "first_directed":
            old = archived[family, seed]
            replay.check(
                old["scores"] == scores.tolist()
                and old["paths"] == paths
                and old["rule"] == asdict(rule),
                "Failed to replicate the archived control",
            )
        captured["families"][family] = dict(
            scores=scores.tolist(), paths=[p["events"] for p in paths]
        )
    return captured


def build(fixture):
    ds, events, cohorts, _ = replay.fixture(fixture)
    ids = replay.scenario_event_ids(events)
    slug, pin, _ = replay.PINS[fixture]
    raw = ROOT / "data/scenarios" / slug / "authchain.csv"
    params = verify.GENERATORS[fixture]
    spec = authchain.AuthChainSpec(**params)
    replay.check(
        pin == verify.PINS[fixture] == ds["sha256"] and authchain.verify_authchain(raw, spec),
        "Regenerated fixture differs",
    )
    source = replay.HERE / "results" / (fixture + ".json.gz")
    original = json.loads(gzip.decompress(source.read_bytes()))
    archived = {
        (c["family"], c["seed"]): c for c in original["cells"] if c["method"] == "graphsage"
    }
    fits = {}
    for arm in verify.ARMS:
        fits[arm] = {str(seed): refit(cohorts, ids, seed, arm, archived) for seed in verify.SEEDS}
        print(fixture, arm, "complete", flush=True)
    return dict(csv=raw.read_bytes().decode("ascii"), fits=fits), source


def run(out):
    replay.check(not out.exists(), "Choose a fresh output directory")
    replay.torch.set_num_threads(1)
    ledger = {}
    inputs = [Path(module.__file__) for module in (authchain, graphsage, replay, verify)] + [
        Path(__file__)
    ]
    for fixture in verify.GENERATORS:
        ledger[fixture], source = build(fixture)
        inputs.append(source)
    tables = verify.tables(ledger)
    out.mkdir(parents=True)
    data = json.dumps(ledger, separators=(",", ":"), allow_nan=False).encode()
    (out / "ledger.json.gz").write_bytes(gzip.compress(data, mtime=0))
    for name, value in tables.items():
        (out / name).write_bytes(value)
    metadata = dict(
        python=platform.python_version(),
        packages={name: version(name) for name in ("torch", "torch-geometric", "numpy")},
        sources={p.relative_to(ROOT).as_posix(): replay.sha(p) for p in inputs},
        outputs={p.name: replay.sha(p) for p in sorted(out.iterdir())},
    )
    (out / "receipt.json").write_bytes(
        (json.dumps(metadata, sort_keys=True, indent=2) + "\n").encode()
    )
    verify.check_directory(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    run(parser.parse_args().out)
