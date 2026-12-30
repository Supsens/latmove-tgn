"""Fit only on validation paths and replay an intact mixed test with the saved TGN."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import platform
import sys
from dataclasses import asdict, replace
from importlib.metadata import version
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np  # noqa: E402
import torch  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from threadpoolctl import threadpool_limits  # noqa: E402

from latmove_tgn.datasets.scenario_adapter import ScenarioAdapter, ScenarioSplit  # noqa: E402
from latmove_tgn.datasets.scenario_pipeline import (  # noqa: E402
    prepare_scenario_data,
    scenario_event_ids,
)
from latmove_tgn.evaluation.thresholds import select_threshold_for_alert_budget  # noqa: E402
from latmove_tgn.models.base import replay_batches  # noqa: E402
from latmove_tgn.models.tgn import TGNScorer  # noqa: E402
from research.atlas_decoder import decoder, report  # noqa: E402

SEEDS = (42, 43, 44)
FILES = {
    "v1": ("authchain", "60a71ed526c4fafc9f4b1690375ee52301151a2643094a7e777e60fab77e6c08"),
    "v2": ("authchain-v2", "17f6c6355a931d1433556d12bc667c11959c1e8e384a147f9a8e9c24cf1a8825"),
}
DESIGN = "650fdf858d52be23944d49fe45f74d00066eb5e7f15ea32eddf1e28307a0cb8b"


def check(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def serialize(data):
    return json.dumps(data, separators=(",", ":"), allow_nan=False).encode()


def passive(e):
    return decoder.Observation(
        e.timestamp,
        e.source_host,
        e.destination_host,
        e.authentication_type,
        e.logon_type,
        e.source_user,
    )


def fit(features, refs):
    y = np.array([int(p in refs) for p in features])
    check(y.sum() == len(refs) == 60, "Development path coverage")
    models = {}
    for name, fields in decoder.VARIANTS.items():
        x = np.array([[f[k] for k in fields] for f in features.values()])
        mean, scale = x.mean(axis=0), x.std(axis=0)
        check(np.all(scale > 0), "Constant development column")
        model = LogisticRegression(
            solver="lbfgs", C=1.0, class_weight="balanced", max_iter=3000, tol=1e-10
        ).fit((x - mean) / scale, y)
        check(model.n_iter_[0] < 3000, "Convergence failure")
        models[name] = dict(
            intercept=float(model.intercept_[0]),
            terms={
                k: dict(mean=float(m), scale=float(s), weight=float(w))
                for k, m, s, w in zip(fields, mean, scale, model.coef_[0], strict=True)
            },
        )
    return models


def checkpoint(name, archive, seed):
    cells = [x for x in archive["cells"] if x["method"] == "tgn" and x["seed"] == seed]
    check(len({x["family"] for x in cells}) == len(cells) == 4, "Missing archival run")
    digest = cells[0]["provenance"]["checkpoint"]
    rule = cells[0]["rule"]
    for cell in cells:
        info = cell["provenance"]
        base = ROOT / "artifacts" / ("scenario-runs-" + name) / info["run"]
        path = base / "checkpoint/tgn.bin"
        check(sha(path) == info["checkpoint"] == digest, "Checkpoint differs")
        check(sha(base / "manifest.json") == info["manifest"], "Run manifest differs")
        check(cell["rule"] == rule, "Different validation cutoffs")
    return path, digest, rule


def study(name):
    slug, pin = FILES[name]
    source = ROOT / "data/scenarios" / slug / "authchain.csv"
    history = HERE.parent / "atlas_families/results" / (name + ".json.gz")
    archive = json.loads(gzip.decompress(history.read_bytes()))
    check(sha(source) == archive["manifest"]["sha256"] == pin, "Input changed")
    original = ScenarioAdapter(source).events()
    ids = scenario_event_ids(original)
    check(len(ids) == len(original), "Duplicate observations")
    # Hide all annotations from feature construction, event scoring and proposal generation.
    clean = tuple(
        replace(e, technique="", scenario_id="", path_id=None, path_order=None, is_malicious=False)
        for e in original
    )
    split = ScenarioSplit(
        train=tuple(e for e in clean if e.timestamp < 115200),
        validation=tuple(e for e in clean if 115200 <= e.timestamp < 147600),
        test=tuple(e for e in clean if e.timestamp >= 147600),
    )
    data = prepare_scenario_data(split, ids)
    val_ids = [ids[e.event_id] for e in split.validation]
    test_ids = [ids[e.event_id] for e in split.test]
    check(all(not e.label for b in data.test for e in b.events.events), "Unexpected label")
    check([i for b in data.test for i in b.events.event_ids] == test_ids, "Test order")
    check([i for b in data.validation for i in b.events.event_ids] == val_ids, "Validation order")
    validation = decoder.Inventory({i: passive(clean[i]) for i in val_ids})
    test = decoder.Inventory({i: passive(clean[i]) for i in test_ids})
    refs = {}
    for i in val_ids:
        label = original[i].path_id
        if label:
            refs.setdefault(label, []).append(i)
    truth = {tuple(p) for p in refs.values()}
    result = dict(csv=source.read_bytes().decode("ascii"), archive=sha(history), fits={})
    print(name, "proposals", len(validation.paths), len(test.paths), flush=True)
    for seed in SEEDS:
        path, digest, rule = checkpoint(name, archive, seed)
        frozen = TGNScorer.load(path)
        state = frozen.memory_snapshot()
        check(state[-2] == tuple(range(test_ids[0])), "Unexpected warm-up IDs")
        fingerprint = frozen.parameter_fingerprint()
        warm = TGNScorer.load(path)
        warm.reset_state()
        for batch in data.train:
            warm.observe(batch)
        prior = replay_batches(warm, data.validation)
        # Reconstruct validation scores with the current CPU libraries. Discrete state
        # and eligibility must match exactly. Keep the archived state and rule for test.
        manifest = json.loads((path.parent.parent / "manifest.json").read_bytes())
        check(tuple(manifest["feature_mean"]) == data.feature_mean, "Training centering")
        check(tuple(manifest["feature_std"]) == data.feature_std, "Training scaling")
        check(warm.memory_snapshot()[1:] == state[1:], "Validation chronology differs")
        check(warm.memory.keys() == frozen.memory.keys(), "Memory host mismatch")
        memory_error = max(
            (frozen.memory[k] - warm.memory[k]).abs().max().item() for k in frozen.memory
        )
        check(memory_error <= 2e-6, "Validation state mismatch")
        current_rule = asdict(select_threshold_for_alert_budget(prior, 50000))
        check(
            all(v == rule[k] for k, v in current_rule.items() if k != "threshold")
            and abs(current_rule["threshold"] - rule["threshold"]) <= 2e-6,
            "Validation rule mismatch",
        )
        v = prior.tolist()
        models = fit(validation.matrix(dict(zip(val_ids, v, strict=True))), truth)
        scores = replay_batches(frozen, data.test).tolist()
        check(frozen.parameter_fingerprint() == fingerprint, "Model changed during replay")
        matrix = test.matrix(dict(zip(test_ids, scores, strict=True)))
        rankings = test.rank(matrix, models)
        result["fits"][str(seed)] = dict(
            checkpoint=digest,
            weights=fingerprint,
            state=decoder.digest(state),
            rule=rule,
            memory_error=memory_error,
            replayed_cutoff=current_rule["threshold"],
            validation=v,
            scores=scores,
            models=models,
            orders={k: decoder.digest(rows) for k, rows in rankings.items()},
        )
        print(name, seed, "test queue digests fixed", flush=True)
    return result


def run(out):
    check(sha(HERE / "DESIGN.md") == DESIGN, "Design changed")
    check(not out.exists(), "Choose a fresh output directory")
    torch.set_num_threads(1)
    with threadpool_limits(limits=1):
        ledger = {name: study(name) for name in FILES}
    out.mkdir(parents=True)
    (out / "ledger.json.gz").write_bytes(gzip.compress(serialize(ledger), mtime=0))
    tables, view = report.build(ledger)
    for name, rows in tables.items():
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        (out / (name + ".csv")).write_bytes(buf.getvalue().encode())
    (out / "view.json").write_bytes(serialize(view))
    receipt = dict(
        python=platform.python_version(),
        versions={k: version(k) for k in ("numpy", "torch", "scikit-learn", "scipy")},
        sources={
            p.relative_to(ROOT).as_posix(): sha(p)
            for p in [HERE / f for f in ("DESIGN.md", "decoder.py", "replay.py", "report.py")]
            + [
                ROOT / "src/latmove_tgn" / f
                for f in (
                    "models/tgn.py",
                    "models/base.py",
                    "datasets/scenario_adapter.py",
                    "datasets/scenario_pipeline.py",
                    "features/causal_features.py",
                    "evaluation/thresholds.py",
                )
            ]
        },
        outputs={f.name: sha(f) for f in sorted(out.iterdir())},
    )
    (out / "receipt.json").write_bytes(
        (json.dumps(receipt, indent=2, sort_keys=True) + "\n").encode()
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", type=Path, default=HERE / "results")
    run(args.parse_args().out)
