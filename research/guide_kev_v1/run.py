"""Offline follow-up: Kev transfer and GUIDE-trained readouts, evaluated on the existing cohort."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import polars as pl

from research.guide_org_v1.features import targets
from research.guide_org_v1.run import ROOT, fresh, now, read_grades, save_json, sha

from . import prepare as p
from .evaluation import META, NEW_ARMS, evaluate_followup
from .readout import fit_readouts

OUT = ROOT / "results_final_delivery" / "guide_kev_v1"
PROTOCOL = ROOT / "docs/superpowers/plans/2026-11-25-guide-kev.md"
NAMES = {
    "kev_released": "Released Kev (transfer)",
    "kev_lanl_head": "LANL-tuned Kev head (transfer)",
    "kev_guide_readout": "Kev + GUIDE readout",
    "exact_logistic": "Exact-field logistic control",
    "kev_plus_exact": "Kev + exact fields (GUIDE readout)",
    "logistic": "Original hashed logistic",
    "static_mlp": "Static neural network",
    "temporal_gnn": "Temporal graph neural",
    "static_xgb": "Static XGBoost",
    "history_xgb": "History XGBoost",
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def check_encoder(location, prep):
    summary = load(location / "encoder.json")
    if summary["states_sha256"] != prep["states.parquet"]:
        raise ValueError("encoder states hash mismatch")
    if (
        sha(location / "representations.npz") != summary["representations_sha256"]
        or summary["n_states"] != prep["unique_prompts"]
    ):
        raise ValueError("representation integrity or coverage mismatch")
    return summary


def check_baseline(old, new):
    paired = {r["arm"]: r for r in new["comparison"]}
    for r in old:
        if r != paired.get(r["arm"]):
            raise ValueError("archived baseline metrics changed")


def run(work, out, fitdir):
    fresh(out)
    if not (work / "prepare.json").exists():
        p.prepare(work)
    prep = load(work / "prepare.json")
    for f in ("states.parquet", "observations.parquet", "controls.json"):
        if sha(work / f) != prep[f]:
            raise ValueError("preparation fingerprint mismatch")
    if sha(p.SOURCE) != p.SOURCE_HASH or prep["input_sha256"] != p.SOURCE_HASH:
        raise ValueError("source fingerprint mismatch")
    encdir = work / "encoded"
    if not (encdir / "encoder.json").is_file():
        subprocess.run(
            [
                sys.executable,
                "-B",
                "-m",
                "research.guide_kev_v1.encoder",
                "--states",
                str(work / "states.parquet"),
                "--out",
                str(encdir),
            ],
            cwd=ROOT,
            check=True,
        )
    encoder = check_encoder(encdir, prep)
    fresh(fitdir)
    start = time.monotonic()
    meta = pl.read_parquet(work / "observations.parquet")
    dev = meta.filter(pl.col("split") != "test")
    test = meta.filter(pl.col("split") == "test")
    dev_org = set(dev["org"])
    test_org = set(test["org"])
    if dev_org & test_org:
        raise ValueError("org overlap")
    grades = read_grades(p.SOURCE, dev_org)
    iy = {}
    for name, n in (("train", 210742), ("validation", 47244)):
        part = dev.filter(pl.col("split") == name)
        y = targets(grades, part.to_pandas())
        keep = y >= 0
        if int(keep.sum()) != n:
            raise ValueError(f"{name} label coverage changed")
        iy[name] = (part["signature"].to_numpy()[keep], y[keep].astype(np.uint8))
    print("Fitting three GUIDE readouts and selecting by validation AP...", flush=True)
    with np.load(encdir / "representations.npz", allow_pickle=False) as cache:
        if not np.array_equal(cache["signature"], np.arange(prep["unique_prompts"])):
            raise ValueError("encoder returned incomplete or reordered signatures")
        scores, fit = fit_readouts(
            cache["embedding"],
            load(work / "controls.json"),
            *iy["train"],
            *iy["validation"],
            cache["released"],
            cache["lanl_tuned"],
            fitdir,
        )
    if set(scores) != set(NEW_ARMS):
        raise ValueError("missing comparison arms")
    signatures = test["signature"].to_numpy()
    ledger = test.select(META).with_columns(
        [pl.Series(arm, scores[arm][signatures]) for arm in NEW_ARMS]
    )
    ledger_path = fitdir / "predictions.parquet"
    ledger.write_parquet(ledger_path)
    prior = load(p.BASELINE / "receipt.json")
    lock = dict(
        predictions_sha256=sha(ledger_path),
        input_sha256=p.SOURCE_HASH,
        baseline_predictions_sha256=prior["predictions_sha256"],
        primary_arm=fit["primary_arm"],
        locked_utc=now(),
        observations_scored=len(test),
        protocol_sha256=sha(PROTOCOL),
    )
    save_json(fitdir / "prediction-lock.json", lock)
    print(
        f"Locked {len(test):,} test scores per arm. "
        f"Primary arm: {fit['primary_arm']}. Evaluating...",
        flush=True,
    )
    result = evaluate_followup(
        p.SOURCE, p.BASELINE, ledger_path, fitdir / "prediction-lock.json", out
    )
    check_baseline(load(p.BASELINE / "evaluation.json")["comparison"], result)
    if (result["incidents"], result["positives"], result["organizations"]) != (45393, 8723, 614):
        raise ValueError("test cohort changed")
    receipt = dict(
        lock=lock,
        preparation=prep,
        encoder=encoder,
        fit=fit,
        readout_and_evaluation_seconds=round(time.monotonic() - start, 2),
        finished_utc=now(),
        software_sha256={
            f.name: sha(f)
            for f in sorted(Path(__file__).parent.glob("*.py"))
            if not f.name.startswith("test_")
        },
        fit_directory=str(fitdir.relative_to(ROOT)) if fitdir.is_relative_to(ROOT) else str(fitdir),
        exact_baseline_reproduction=True,
    )
    save_json(out / "receipt.json", receipt)
    write_report(out, result, receipt)
    from .audit import audit_published

    audited = audit_published(out)
    max_difference = audited["max_abs_difference"]
    print(f"Independent AP audit: maximum difference {max_difference:.2g}", flush=True)
    print(f"Results: {out}", flush=True)
    return result


def write_report(out, result, receipt):
    fit = receipt["fit"]
    primary = fit["primary_arm"]
    ranked = result["comparison"]
    matched = {r["arm"]: r for r in ranked}
    row = matched[primary]
    text = [
        "# Kev on Microsoft GUIDE: unseen-organization incident triage",
        "",
        f"**Primary Kev configuration selected by validation AP:** {NAMES[primary]}. "
        f"Validation AP {fit['arms'][primary]['validation_ap']:.4f}; held-out AP {row['ap']:.4f}. "
        f"The highest observed pooled test AP across all arms was {ranked[0]['ap']:.4f} "
        f"({NAMES[ranked[0]['arm']]}).",
        "",
        f"One million public evidence rows; {result['test_observations']:,} held-out incidents "
        f"scored, {result['incidents']:,} with eligible verdicts from "
        f"{result['organizations']:,} organizations. "
        f"{result['positives']:,} were true positive ({result['prevalence']:.2%}). "
        "Ranks can tie and point differences alone do not establish superiority.",
        "",
        "| Model | Validation AP (new arms) | Test AP | AUROC | Competitive hits/reviews |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in ranked:
        arm = r["arm"]
        val = f"{fit['arms'][arm]['validation_ap']:.4f}" if arm in fit["arms"] else "—"
        text.append(
            f"| {NAMES[arm]} | {val} | {r['ap']:.4f} | {r['auroc']:.4f} | "
            f"{r['competitive_hits']:,}/{r['competitive_reviewed']:,} |"
        )
    text += [
        "",
        "## Is the AP difference distinguishable across sites?",
        "",
        "Paired pooled AP differences, resampling organizations 500 times. If bounds cross zero, "
        "this evaluation does not distinguish the two models on that comparison.",
        "",
        "| Comparison | Difference | 95% interval |",
        "|---|---:|---:|",
    ]
    for c in result["kev_contrasts"]:
        text.append(
            f"| {NAMES[c['left']]} minus {NAMES[c['right']]} | {c['estimate']:+.4f} | "
            f"[{c['ci_lower']:+.4f}, {c['ci_upper']:+.4f}] |"
        )
    text += [
        "",
        "## Interpretation",
        "",
        "Released and LANL-tuned refer to unchanged binary pointer heads on a new GUIDE question. "
        "The GUIDE readouts learn logistic coefficients on frozen neural features, optionally with "
        "exact structured inputs. They do not fine-tune the backbone. Compare the combined arm "
        "with the exact-field control to isolate any gain beyond preserving detector codes.",
        "",
        "This follow-up used a previously reported test set, not a second independent cohort. "
        "The grades cover incident triage, not host-to-host paths. Pretraining overlap cannot "
        "be ruled out. Scores were expanded to one per incident. Reviewers have up to five slots "
        "per site per closed eight-hour shift. No prospective or calibration claim is made.",
        "",
        "[Procedure and rebuild instructions](../../research/guide_kev_v1/README.md) · "
        "[Frozen score and fit receipts](receipt.json) · [Full comparison](comparison.csv) · "
        "[Intervals](kev_contrasts.csv) · [Microsoft GUIDE paper](https://arxiv.org/abs/2407.09017).",
        "",
        "[Precision-recall curves](precision-recall.svg) · [Independent AP check](ap-audit.json).",
    ]
    (out / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=p.WORK)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    work = args.cache.resolve()
    run(work, args.out.resolve(), work / "fits" / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ"))
