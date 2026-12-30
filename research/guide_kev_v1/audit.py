"""Independently check pooled AP and draw three PR curves after GUIDE results are published."""

from __future__ import annotations

import argparse
import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import polars as pl

from research.guide_org_v1.features import split_for
from research.guide_org_v1.run import ARMS as ARCHIVED
from research.guide_org_v1.run import ROOT, sha

from . import prepare
from .evaluation import NEW_ARMS

_KEY = ["org", "incident"]
_META = [*_KEY, "decision_time", "lateral"]
_ALL = (*ARCHIVED, *NEW_ARMS)
_KEV_LABELS = {
    "kev_released": "released head",
    "kev_lanl_head": "LANL head",
    "kev_guide_readout": "GUIDE readout",
    "kev_plus_exact": "GUIDE readout + exact fields",
}
_TOL = 1e-12


def step_curve(labels, scores):
    """Increasing recall, precision at each complete score threshold, and rectangular AP."""
    y, s = np.asarray(labels), np.asarray(scores, dtype=np.float64)
    if (
        y.ndim != 1
        or y.shape != s.shape
        or not np.isin(y, [0, 1]).all()
        or not np.isfinite(s).all()
        or not np.any(y)
    ):
        raise ValueError("AP requires aligned finite scores, binary labels, and a positive")
    _, groups = np.unique(s, return_inverse=True)  # Keys ascending, then traverse descending.
    count = np.bincount(groups)[::-1]
    hits = np.bincount(groups[y == 1], minlength=len(count))[::-1]
    recall = np.cumsum(hits) / hits.sum()
    precision = np.cumsum(hits) / np.cumsum(count)
    ap = float(np.sum(hits * precision) / hits.sum())
    return np.r_[0.0, recall], np.r_[1.0, precision], ap


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _scores(path, arms, n):
    frame = pl.read_parquet(path)
    if (
        set(frame.columns) != {*_META, *arms}
        or len(frame) != n
        or not n
        or frame.select(_KEY).n_unique() != n
        or any(frame.null_count().row(0))
        or any(frame.schema[k] != pl.String for k in _KEY)
        or frame.schema["lateral"] != pl.Boolean
        or not frame.schema["decision_time"].is_integer()
        or any(not frame.schema[a].is_numeric() for a in arms)
    ):
        raise ValueError("Unexpected score ledger schema, coverage, nulls, or duplicate keys")
    if any(split_for(site) != "test" for site in frame["org"].unique()) or any(
        frame[k].str.strip_chars().eq("").any() for k in _KEY
    ):
        raise ValueError("Empty or non-held-out ledger key")
    if not frame.select(
        pl.all_horizontal(pl.col(a).is_finite() & pl.col(a).is_between(0, 1) for a in arms).all()
    ).item():
        raise ValueError("Score ledger contains a non-finite or out-of-range probability")
    return frame


def _graded(source, all_scores):
    # Same eligibility definition, implemented independently of the publication's targets().
    keys = ["OrgId", "IncidentId"]
    clean = (
        pl.scan_parquet(source)
        .select(pl.col(k).fill_null("").str.strip_chars() for k in [*keys, "IncidentGrade"])
        .filter(
            pl.col("OrgId").is_in(all_scores["org"].unique().to_list())
            & (pl.col("IncidentGrade") != "")
        )
        .group_by(keys)
        .agg(pl.col("IncidentGrade").unique())
        .filter(pl.col("IncidentGrade").list.len() == 1)
        .with_columns(pl.col("IncidentGrade").list.first())
        .filter(pl.col("IncidentGrade").is_in(["TruePositive", "BenignPositive", "FalsePositive"]))
        .select(
            pl.col("OrgId").alias("org"),
            pl.col("IncidentId").alias("incident"),
            (pl.col("IncidentGrade") == "TruePositive").alias("y"),
        )
        .collect()
    )
    return all_scores.join(clean, on=_KEY, how="inner", validate="1:1")


def _table(rows):
    if len(rows) != len(_ALL) or {r["arm"] for r in rows} != set(_ALL):
        raise ValueError("Published comparison must include exactly one row per expected arm")
    return {r["arm"]: r for r in rows}


def _svg(curves, primary, prevalence):
    # Explicit noninteractive SVG canvas; no browser, display, or external fonts required.
    import matplotlib as mpl
    from matplotlib.backends.backend_svg import FigureCanvasSVG
    from matplotlib.figure import Figure

    with mpl.rc_context({"svg.fonttype": "none", "svg.hashsalt": "guide-kev-ap-audit"}):
        fig = Figure(figsize=(8.4, 5.4), layout="constrained")
        FigureCanvasSVG(fig)
        ax = fig.subplots()
        for arm, label, color, style in (
            (primary, f"Validation-selected Kev: {_KEV_LABELS[primary]}", "#005A8D", "-"),
            ("exact_logistic", "Exact-field logistic", "#A34200", "--"),
            ("logistic", "Archived hashed logistic", "#006C58", "-."),
        ):
            recall, precision, ap = curves[arm]
            # Increasing recall: the precision after adding the whole score group is
            # the height of the rectangle to its LEFT, including when the score ties.
            ax.step(
                recall,
                precision,
                where="pre",
                color=color,
                linestyle=style,
                linewidth=1.8,
                label=f"{label}  (AP {ap:.4f})",
            )
        ax.axhline(
            prevalence,
            color="#444444",
            linestyle=":",
            linewidth=1.6,
            label=f"Positive prevalence  ({prevalence:.1%})",
        )
        ax.set(
            title="GUIDE held-out incidents: precision and recall",
            xlabel="Recall",
            ylabel="Precision",
            xlim=(0, 1),
            ylim=(0, 1.02),
        )
        ax.grid(True, alpha=0.18)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), frameon=False, ncols=2)
        buffer = io.BytesIO()
        fig.savefig(buffer, format="svg", metadata={"Date": None})
    namespace = "http://www.w3.org/2000/svg"
    ET.register_namespace("", namespace)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    svg = ET.fromstring(buffer.getvalue())
    svg.set("role", "img")
    svg.set("aria-labelledby", "audit-title audit-desc")
    for index, (tag, text) in enumerate(
        (
            ("title", "Precision-recall curves on held-out GUIDE incidents"),
            (
                "desc",
                f"Validation-selected Kev ({_KEV_LABELS[primary]}), exact-field logistic, and "
                f"archived hashed logistic are shown. Dotted line: prevalence {prevalence:.1%}. "
                "Each step adds a whole score group. Full AP values are in ap-audit.json.",
            ),
        )
    ):
        elem = ET.Element(f"{{{namespace}}}{tag}", id=f"audit-{tag}")
        elem.text = text
        svg.insert(index, elem)
    return ET.tostring(svg, encoding="utf-8", xml_declaration=True)


def audit_published(out: Path) -> dict:
    """Check lock and hash chain before reading grades; do not select or refit an arm."""
    out = Path(out)
    receipt, result = _load(out / "receipt.json"), _load(out / "evaluation.json")
    prior = _load(prepare.BASELINE / "receipt.json")
    fit_dir, prior_dir = ROOT / receipt["fit_directory"], ROOT / prior["work_directory"]
    lock, old_lock = (
        _load(fit_dir / "prediction-lock.json"),
        _load(prior_dir / "prediction-lock.json"),
    )
    new_file, old_file = fit_dir / "predictions.parquet", prior_dir / "predictions.parquet"
    new_hash, old_hash = sha(new_file), sha(old_file)
    if not (
        lock == receipt["lock"]
        and sha(prepare.SOURCE)
        == prepare.SOURCE_HASH
        == lock["input_sha256"]
        == result["input_sha256"]
        == old_lock["input_sha256"]
        == prior["input_sha256"]
        and new_hash == lock["predictions_sha256"] == result["predictions_sha256"]
        and old_hash
        == old_lock["predictions_sha256"]
        == prior["predictions_sha256"]
        == lock["baseline_predictions_sha256"]
        == result["baseline_predictions_sha256"]
    ):
        raise ValueError("Pinned source or retained score ledger/lock hash mismatch")
    primary = lock["primary_arm"]
    if not (
        primary in _KEV_LABELS and primary == result["primary_arm"] == receipt["fit"]["primary_arm"]
    ):
        raise ValueError("The published primary does not match the locked validation selection")
    n = lock["observations_scored"]
    if (
        not n
        == old_lock["observations_scored"]
        == prior["observations_scored"]
        == result["test_observations"]
    ):
        raise ValueError("Locked ledger coverage counts disagree")
    table = _table(pl.read_csv(out / "comparison.csv").to_dicts())
    result_table = _table(result["comparison"])
    old_scores, new_scores = _scores(old_file, ARCHIVED, n), _scores(new_file, NEW_ARMS, n)
    joined = old_scores.join(new_scores, on=_META, how="inner", validate="1:1")
    if len(joined) != n:
        raise ValueError("Locked ledger coverage or decision metadata do not align")

    eligible = _graded(prepare.SOURCE, joined)
    y = eligible["y"].to_numpy()
    incidents, positives = len(eligible), int(y.sum())
    if not (
        incidents == result["incidents"]
        and positives == result["positives"]
        and n - incidents == result["test_ineligible"]
        and eligible["org"].n_unique() == result["organizations"]
    ):
        raise ValueError("Reconstructed graded incident cohort differs from publication")
    arms, curves = {}, {}
    for name in _ALL:
        curve = step_curve(y, eligible[name].to_numpy())
        ap = curve[-1]
        csv_ap = float(table[name]["ap"])
        for row in (table[name], result_table[name]):
            other = float(row["ap"])
            if not (
                np.isfinite(other)
                and abs(ap - other) <= _TOL
                and row["incidents"] == incidents
                and row["positives"] == positives
            ):
                raise ValueError(f"{name}: published AP or incident counts disagree")
        arms[name] = {
            "recomputed_ap": ap,
            "published_ap": csv_ap,
            "abs_difference": abs(ap - csv_ap),
            "score_thresholds": len(curve[0]) - 1,
        }
        if name in (primary, "exact_logistic", "logistic"):
            curves[name] = curve
    prevalence = positives / incidents
    audit = {
        "method": "Sum of precision after each entire tied score group times its recall increment",
        "scope": "Post-lock descriptive check only; no fitting or selection",
        "primary_arm": primary,
        "observations": n,
        "incidents": incidents,
        "positives": positives,
        "prevalence": prevalence,
        "input_sha256": prepare.SOURCE_HASH,
        "predictions_sha256": new_hash,
        "baseline_predictions_sha256": old_hash,
        "comparison_sha256": sha(out / "comparison.csv"),
        "arms": arms,
        "absolute_tolerance": _TOL,
        "max_abs_difference": max(r["abs_difference"] for r in arms.values()),
    }
    figure = _svg(curves, primary, prevalence)
    (out / "precision-recall.svg").write_bytes(figure)
    (out / "ap-audit.json").write_text(
        json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return audit


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="Finished publication directory")
    audited = audit_published(parser.parse_args().out)
    print(
        f"Reproduced all {len(audited['arms'])} APs; max error {audited['max_abs_difference']:.3g}"
    )
