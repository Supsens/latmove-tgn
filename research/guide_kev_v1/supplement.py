"""Explicitly post-hoc: compare the observed top-ranked hybrid with its exact-field control."""

import argparse
import json
from pathlib import Path

import numpy as np

from research.guide_org_v1.evaluate import _RankedAP
from research.guide_org_v1.run import ROOT, sha

from . import prepare
from .audit import _graded, _scores, step_curve
from .evaluation import NEW_ARMS


def paired(y, orgs, left, right):
    sites, ids = np.unique(orgs, return_inverse=True)
    a, b = (_RankedAP.prepare(y, s, ids) for s in (left, right))
    pos = np.bincount(ids[y == 1], minlength=len(sites))
    count = np.bincount(ids)
    draws = np.random.default_rng(20261125).integers(0, len(sites), size=(500, len(sites)))
    sampled = []
    for pick in draws:
        w = np.bincount(pick, minlength=len(sites))
        p = int(w @ pos)
        if 0 < p < int(w @ count):
            sampled.append(a.weighted_ap(w, p) - b.weighted_ap(w, p))
    lo, hi = np.quantile(sampled, [0.025, 0.975])
    return dict(
        estimate=step_curve(y, left)[-1] - step_curve(y, right)[-1],
        ci_lower=float(lo),
        ci_upper=float(hi),
        valid_draws=len(sampled),
        sites=len(sites),
        seed=20261125,
    )


def analyze(out):
    audit = json.loads((out / "ap-audit.json").read_text())
    receipt = json.loads((out / "receipt.json").read_text())
    fit = ROOT / receipt["fit_directory"]
    file = fit / "predictions.parquet"
    lock = json.loads((fit / "prediction-lock.json").read_text())
    if not (
        lock == receipt["lock"]
        and sha(file) == audit["predictions_sha256"] == lock["predictions_sha256"]
        and sha(prepare.SOURCE)
        == prepare.SOURCE_HASH
        == audit["input_sha256"]
        == lock["input_sha256"]
        and sha(out / "comparison.csv") == audit["comparison_sha256"]
    ):
        raise ValueError("archived predictions, input or audited comparison changed")
    frame = _graded(prepare.SOURCE, _scores(file, NEW_ARMS, audit["observations"]))
    if len(frame) != audit["incidents"] or int(frame["y"].sum()) != audit["positives"]:
        raise ValueError("eligible cohort mismatch")
    r = paired(
        frame["y"].to_numpy().astype(int),
        frame["org"].to_numpy(),
        frame["kev_plus_exact"].to_numpy(),
        frame["exact_logistic"].to_numpy(),
    )
    r.update(
        left="kev_plus_exact",
        right="exact_logistic",
        scope="post-hoc descriptive: observed top arm; not selection-adjusted",
        predictions_sha256=lock["predictions_sha256"],
    )
    (out / "posthoc-hybrid-vs-control.json").write_text(
        json.dumps(r, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(r))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", type=Path, default=ROOT / "results_final_delivery" / "guide_kev_v1"
    )
    analyze(parser.parse_args().out)
