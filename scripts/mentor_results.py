"""Rebuild mentor-facing CSVs from archived scores, not synthetic replay events."""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import polars as pl
from sklearn.metrics import average_precision_score

from scripts.lab_evidence import load_benchmark, load_corrected_control
from scripts.lab_flow_evidence import load_flow_evidence
from scripts.lab_kev_evidence import load_kev
from scripts.run_mentor_fusion import METRICS, PLAN, RESULTS, compute, file_digest

ROOT = Path(__file__).resolve().parents[1]
XGB_SUMMARY_SHA = "d50f2d94f5c6cbfcb8651e6af681b719d14f0c3fa534bad294be9ef653c7e76a"
FILES = {
    "benchmark": "historical_benchmark.csv",
    "corrected_control": "paired_validation.csv",
    "fusion": "matched_tgn_fusion.csv",
    "flow": "focused_flow.csv",
    "xgb_fusion": "matched_xgboost_tgn.csv",
    "kev": "kev_annotation_proxy.csv",
}


def csv_text(study: str, evidence: dict[str, Any]) -> str:
    if study == "corrected_control":
        fields = ["seed", "reused_ap", "recomputed_ap", "delta_ap"]
        rows = evidence["seeds"]
    elif study == "fusion":
        fields = ["seed", *METRICS]
        rows = evidence["rows"]
    elif study in {"xgb_fusion", "kev"}:
        fields = list(evidence["rows"][0])
        rows = evidence["rows"]
    else:
        fields = ["id", "label", "average_precision", "f1", "precision", "recall"]
        if study == "flow":
            fields.insert(0, "seed")
        rows = evidence["rows"]
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=["study", *fields], extrasaction="ignore")
    writer.writeheader()
    writer.writerows({"study": study, **row} for row in rows)
    return buf.getvalue()


def load_fusion(root: Path) -> dict[str, Any]:
    plan_sha = "ebf166b509d1227d3bf21387feb11de44fdc66f0defed5b4a3cd1f86c5260439"
    if file_digest(root / PLAN) != plan_sha:
        raise ValueError("The pre-specified fusion plan has changed")
    rows, summary, _ = compute(root)
    saved = json.loads((root / RESULTS / "summary.json").read_text(encoding="utf-8"))
    if summary != saved:
        raise ValueError("Recalculated fusion differs from the archived summary")
    return {
        "title": "Matched TGN and pair-rarity ablation", "rows": rows, "summary": summary,
        "sources": [PLAN.as_posix(), (RESULTS / "per_seed.csv").as_posix(),
                    (RESULTS / "provenance.json").as_posix(), "scripts/run_mentor_fusion.py"],
        "caveats": ["A pre-specified 50:50 offline average of the corrected TGN and rarity ranks.",
                    "Ranking uses the complete validation score vector, not streaming inference.",
                    "Five seeds, one retrospective slice. No independent holdout or live claim."],
    }


def load_xgb_study(root: Path) -> dict[str, Any]:
    folder = Path("results_tgn_jev_study/xgb_tgn_fixed")
    source = root / folder / "summary.json"
    # The summary pin binds the fixed plan, constituent audit, and exported prediction bytes.
    if file_digest(source) != XGB_SUMMARY_SHA:
        raise ValueError("The archived XGBoost/TGN summary does not match its release")
    result = json.loads(source.read_text(encoding="utf-8"))
    prediction = root / folder / "test_predictions.parquet"
    if file_digest(prediction) != result["provenance"]["predictions_sha256"]:
        raise ValueError("The aligned XGBoost/TGN prediction file changed")
    frames = pl.read_parquet(prediction)
    truth = frames["label"].to_numpy()
    if frames.height != 250_050 or frames["event_id"].n_unique() != frames.height:
        raise ValueError("Missing or duplicate XGBoost/TGN test rows")
    keys = {"xgboost_supervised-s42": "xgboost_score", "tgn-s42": "tgn_score",
            "fixed_xgb_tgn-s42": "fixed_hybrid_score"}
    for row in result["rows"]:
        scores = frames[keys[row["id"]]].to_numpy()
        mask = (scores >= row["threshold"] if row["threshold_semantics"] == "inclusive"
                else scores > row["threshold"])
        ap = float(average_precision_score(truth, scores))
        tp = int(truth[mask].sum())
        if (not math.isclose(row["average_precision"], ap, abs_tol=1e-12)
                or row["true_alerts"] != tp or row["false_alerts"] != int(mask.sum()) - tp):
            raise ValueError("Recalculated XGBoost/TGN metrics differ from the archived result")
    return {**result, "title": "Fixed XGBoost and TGN comparison",
            "sources": [(folder / f).as_posix() for f in
                        ("PLAN-2026-11-24.md", "summary.json", "test_predictions.parquet")]}


def atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", delete=False, dir=path.parent,
        ) as tmp:
            name = tmp.name
            tmp.write(content)
        os.replace(name, path)
    finally:
        if name is not None:
            Path(name).unlink(missing_ok=True)


def historical_figure(study: dict[str, Any]) -> str:
    """Deterministic vector chart; axis and labels are in AP units, not percentages."""
    rows = sorted(study["rows"], key=lambda r: -r["average_precision"])
    x, unit = 236, 3000  # 150 px per 0.05 AP; same scale for every model.
    xmax = max(.15, max(row["average_precision"] for row in rows))
    width = int(x + xmax * unit + 120)
    height = 134 + 37 * len(rows)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}" role="img" aria-labelledby="title desc">',
        '<title id="title">Historical LANL benchmark: mean test average precision</title>',
        '<desc id="desc">Five training seeds on the same test split. '
        'Higher is better. The base TGN is highlighted in teal.</desc>',
        '<rect width="100%" height="100%" fill="white"/>',
        '<g fill="#232b2e" font-family="Arial, sans-serif">',
        '<text x="12" y="26" font-size="20" font-weight="bold">Historical LANL benchmark</text>',
        '<text x="12" y="51" font-size="14">Mean test AP across five training seeds</text>',
    ]
    for i, row in enumerate(rows):
        y = 83 + i * 37
        val = row["average_precision"]
        fill = "#006962" if row["id"] == "tgn" else "#a2abad"
        parts.extend([
            f'<text x="12" y="{y}" font-size="14">{escape(row["label"])}</text>',
            f'<rect x="{x}" y="{y - 14}" width="{val * unit:.4f}" height="17" fill="{fill}"/>',
            f'<text x="{x + val * unit + 9:.2f}" y="{y}" font-size="14">{val:.4f}</text>',
        ])
    baseline = 83 + len(rows) * 37 - 12
    parts.append(f'<path d="M{x} {baseline}h{xmax * unit}" fill="none" stroke="#7c8588"/>')
    for tick in range(round(xmax * 100) // 5 + 1):
        pos = x + tick * .05 * unit
        parts.append(f'<text x="{pos}" y="{baseline + 21}" text-anchor="middle" '
                     f'font-size="12">{tick * .05:.2f}</text>')
    parts.append('</g></svg>')
    return "\n".join(parts) + "\n"


def research_note(
    studies: dict[str, Any], errors: dict[str, str], root: Path, output: Path,
) -> str:
    lines = [
        "# Mentor results", "",
        "These files are rebuilt from archived experiments, not from the synthetic computer "
        "replay. Rebuild with `Rebuild-Mentor-Results.cmd` or `Start-Computer-Lab.cmd` in "
        "the parent folder. Neither command retrains the models.", "",
    ]
    if errors:
        lines.extend(["**Incomplete build.** Do not use older exports for unavailable studies. "
                      "Consult provenance.json for verified files from this build.", ""])
    for key, data in studies.items():
        filename = FILES[key]
        lines.extend([f"## {data.get('title', 'Focused LANL network-flow comparison')}", "",
                      f"[Download the table]({filename}).", ""])
        if key == "benchmark":
            lines.extend(["| Model | Mean AP | Mean F1 | Precision | Recall |",
                          "|---|---:|---:|---:|---:|"])
            for row in sorted(data["rows"], key=lambda r: -r["average_precision"]):
                nums = " | ".join(f"{row[k]:.4f}" for k in ("average_precision", "f1",
                                                           "precision", "recall"))
                lines.append(f"| {row['label']} | {nums} |")
            lines.extend(["", f"Base TGN exceeded GraphSAGE on AP in "
                          f"{data['ap_wins_over_graphsage']}/{data['paired_seed_count']} seeds "
                          "despite its higher mean. The leaderboard does not establish "
                          "statistical superiority.", "",
                          "[Vector figure](historical_average_precision.svg).", ""])
        elif key == "corrected_control":
            mean_ap = data["means"]
            wins = sum(r["delta_ap"] > 0 for r in data["seeds"])
            lines.append(f"Mean validation AP: {mean_ap['reused_ap']:.4f} control vs "
                         f"{mean_ap['recomputed_ap']:.4f} corrected; "
                         f"{wins}/{len(data['seeds'])} positive differences.\n")
            lines.extend([data["verification_note"], ""])
        elif key == "fusion":
            means = data["summary"]["mean"]
            lines.append(f"Mean validation AP: rarity {means['pair_rarity_ap']:.6f}, corrected "
                         f"TGN {means['corrected_tgn_ap']:.6f}, fixed fusion "
                         f"{means['hybrid_ap']:.6f}. Absolute difference vs corrected TGN: "
                         f"{means['hybrid_minus_tgn_ap']:+.6f}.\n")
        elif key == "kev":
            for r in data["rows"]:
                ap = r["average_precision"]
                lines.append(f"- {r['label']}: annotation-membership AP {ap:.6f}")
            lines.append("")
        elif key == "xgb_fusion":
            for r in data["rows"]:
                lines.append(f"- {r['label']}: test AP {r['average_precision']:.6f}; "
                             f"{r['true_alerts']} matched alerts, {r['false_alerts']} unmatched.")
            lines.append("")
        else:
            c = data["coverage"]
            lines.append(f"Audited coverage: {c['verified_focused']}/{c['registered_focused']} "
                         "planned runs. Compare within a seed; do not average missing entries.\n")
        lines.extend("- " + c for c in data["caveats"])
        lines.extend(["", "Sources:", ""])
        for source in data["sources"]:
            try:
                link = Path(os.path.relpath(root / source, start=output)).as_posix()
            except ValueError:  # e.g. a Windows export to a different drive
                link = (root / source).resolve().as_posix()
            lines.append(f"- [{source}](<{link}>)")
        lines.append("")
    lines.append("Kept separate: the Kev annotation-membership pilot, the simulated network "
                 "activity, and retrospective test/validation results are not interchangeable.\n")
    return "\n".join(lines)


def build_reports(root: Path, output: Path) -> tuple[dict[str, Any], dict[str, str]]:
    reports: dict[str, Any] = {}
    errors: dict[str, str] = {}
    loaders = {
        "benchmark": load_benchmark, "corrected_control": load_corrected_control,
        "fusion": load_fusion, "flow": load_flow_evidence, "xgb_fusion": load_xgb_study,
        "kev": load_kev,
    }
    for study, load in loaders.items():
        try:
            payload = load(root)
            atomic_write(output / FILES[study], csv_text(study, payload))
            if study == "benchmark":
                figure = output / "historical_average_precision.svg"
                atomic_write(figure, historical_figure(payload))
            reports[study] = payload
        except (ValueError, KeyError, OSError) as exc:
            errors[study] = str(exc)
    manifest = {
        "scope": "Exports of archived experiments; regeneration does not retrain models.",
        "verified_files_this_build": {key: FILES[key] for key in reports},
        "errors": errors,
        "studies": {
            key: {k: v for k, v in value.items() if k not in {"rows", "seeds"}}
            for key, value in reports.items()
        },
    }
    atomic_write(output / "provenance.json", json.dumps(manifest, indent=2) + "\n")
    atomic_write(output / "README.md", research_note(reports, errors, root, output))
    return reports, errors


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=ROOT / "results_mentor")
    args = cli.parse_args()
    verified, failed = build_reports(ROOT, args.out)
    for name in verified:
        print(f"Verified and wrote {args.out / FILES[name]}")
    for name, reason in failed.items():
        print(f"UNAVAILABLE: {name}: {reason}")
    raise SystemExit(int(bool(failed)))
