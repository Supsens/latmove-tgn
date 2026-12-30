"""Pre-registered G1-G4 gate verdicts for AuthChain STAR-TGN and LANL validity.

Reads scenario summary CSVs (one row per model/seed/held-out-technique run)
plus the LANL per-seed metrics, and evaluates the gates recorded in
docs/experiment-protocol.md before STAR-TGN was written:

- G1 (primary): star_tgn mean unseen-technique recall exceeds tgn with
  non-overlapping bootstrap 95% confidence intervals.
- G2: star_tgn scenario detection rate and true-edge coverage are not
  lower than tgn.
- G3 (mechanism): star_tgn exceeds star_tgn_no_rps on mean unseen recall.
- G4 (external validity): on LANL, star_tgn mean AP is not worse than
  GRU beyond the seed confidence interval.

Exit status is always zero; the JSON verdict carries pass/fail/pending per
gate so a human applies the decision rule (G1+G3 pass -> paper).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Annotated, cast

import typer

from latmove_tgn.reporting.aggregate import (
    REPORTING_SEED,
    aggregate_values,
    bootstrap_confidence_interval,
)

app = typer.Typer()


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _values(
    rows: list[dict[str, str]], model: str, column: str
) -> tuple[float, ...]:
    parsed = []
    for row in rows:
        if row.get("model_name") != model:
            continue
        raw = (row.get(column) or "").strip()
        if not raw:
            continue
        try:
            value = float(raw)
        except ValueError:
            continue
        parsed.append(value)
    return tuple(parsed)


def _stats(values: tuple[float, ...]) -> dict[str, object]:
    import numpy as np

    summary = aggregate_values(values)
    low, high = bootstrap_confidence_interval(
        np.asarray(values, dtype=np.float64), REPORTING_SEED
    )
    return {
        "count": summary.count,
        "mean": summary.mean,
        "std": summary.standard_deviation,
        "min": summary.minimum,
        "max": summary.maximum,
        "ci95": [low, high],
    }


def _gate(verdict: bool | None, detail: str) -> dict[str, object]:
    status = "pending" if verdict is None else ("pass" if verdict else "fail")
    return {"status": status, "detail": detail}


@app.command()
def check(
    v1: Annotated[Path, typer.Option()] = Path("results/scenario/metrics.csv"),
    v2: Annotated[Path, typer.Option()] = Path("results/scenario/v2_metrics.csv"),
    lanl_per_seed: Annotated[Path, typer.Option()] = Path(
        "results/per_seed/metrics.csv"
    ),
    out: Annotated[Path, typer.Option()] = Path(
        "results/scenario/gate_verdict.json"
    ),
    budget: Annotated[int | None, typer.Option()] = None,
    lanl_star_ap: Annotated[Path, typer.Option()] = Path(
        "results/scenario/lanl_star_ap.json"
    ),
) -> None:
    """Evaluate G1-G4 from scenario CSVs and LANL per-seed metrics."""

    scenario_rows: list[dict[str, str]] = []
    for path in (v1, v2):
        if path.is_file():
            scenario_rows.extend(_read_rows(path))
    if budget is not None:
        scenario_rows = [
            row
            for row in scenario_rows
            if (row.get("alert_budget_per_million") or "").strip()
            and float(row["alert_budget_per_million"]) == budget
        ]
    verdict: dict[str, object] = {
        "scenario_run_count": len(scenario_rows),
        "v1_present": v1.is_file(),
        "v2_present": v2.is_file(),
    }

    star = _values(scenario_rows, "star_tgn", "unseen_technique_recall")
    tgn = _values(scenario_rows, "tgn", "unseen_technique_recall")
    no_rps = _values(scenario_rows, "star_tgn_no_rps", "unseen_technique_recall")
    if star and tgn:
        star_stats, tgn_stats = _stats(star), _stats(tgn)
        verdict["star_recall"] = star_stats
        verdict["tgn_recall"] = tgn_stats
        star_ci = star_stats["ci95"]
        tgn_ci = tgn_stats["ci95"]
        assert isinstance(star_ci, list) and isinstance(tgn_ci, list)
        passed = bool(
            cast(float, star_stats["mean"]) > cast(float, tgn_stats["mean"])
            and cast(float, star_ci[0]) > cast(float, tgn_ci[1])
        )
        verdict["G1"] = _gate(
            passed,
            f"star_tgn mean {star_stats['mean']:.4f} "
            f"CI [{star_ci[0]:.4f}, {star_ci[1]:.4f}] vs tgn mean "
            f"{tgn_stats['mean']:.4f} CI [{tgn_ci[0]:.4f}, {tgn_ci[1]:.4f}] "
            f"(n={star_stats['count']}/{tgn_stats['count']})",
        )
    else:
        verdict["G1"] = _gate(None, "insufficient star_tgn/tgn scenario rows")

    sdr_star = _values(scenario_rows, "star_tgn", "scenario_detection_rate")
    sdr_tgn = _values(scenario_rows, "tgn", "scenario_detection_rate")
    tec_star = _values(scenario_rows, "star_tgn", "true_edge_coverage")
    tec_tgn = _values(scenario_rows, "tgn", "true_edge_coverage")
    if sdr_star and sdr_tgn and tec_star and tec_tgn:
        passed = bool(
            sum(sdr_star) / len(sdr_star) >= sum(sdr_tgn) / len(sdr_tgn)
            and sum(tec_star) / len(tec_star) >= sum(tec_tgn) / len(tec_tgn)
        )
        verdict["G2"] = _gate(
            passed,
            f"SDR star {sum(sdr_star) / len(sdr_star):.4f} vs tgn "
            f"{sum(sdr_tgn) / len(sdr_tgn):.4f}; TEC star "
            f"{sum(tec_star) / len(tec_star):.4f} vs tgn "
            f"{sum(tec_tgn) / len(tec_tgn):.4f}",
        )
    else:
        verdict["G2"] = _gate(None, "insufficient detection/coverage rows")

    if star and no_rps:
        star_mean = sum(star) / len(star)
        rps_mean = sum(no_rps) / len(no_rps)
        verdict["G3"] = _gate(
            bool(star_mean > rps_mean),
            f"star_tgn mean {star_mean:.4f} (n={len(star)}) vs "
            f"star_tgn_no_rps mean {rps_mean:.4f} (n={len(no_rps)})",
        )
    else:
        verdict["G3"] = _gate(None, "insufficient ablation rows")

    if lanl_per_seed.is_file():
        lanl_rows = _read_rows(lanl_per_seed)
        lanl_star: tuple[float, ...] = ()
        if lanl_star_ap.is_file():
            payload = json.loads(lanl_star_ap.read_text(encoding="utf-8"))
            seeds = payload.get("seeds", {})
            assert isinstance(seeds, dict)
            lanl_star = tuple(float(v) for v in seeds.values())
            verdict["g4_star_sources"] = sorted(payload.get("source_run_ids", []))
        else:
            lanl_star = _values(lanl_rows, "star_tgn", "average_precision")
        lanl_gru = _values(lanl_rows, "gru", "average_precision")
        if lanl_star and lanl_gru:
            star_stats, gru_stats = _stats(lanl_star), _stats(lanl_gru)
            gru_ci = gru_stats["ci95"]
            assert isinstance(gru_ci, list)
            passed = bool(cast(float, star_stats["mean"]) >= cast(float, gru_ci[0]))
            verdict["G4"] = _gate(
                passed,
                f"LANL AP star_tgn mean {cast(float, star_stats['mean']):.4f} "
                f"(n={star_stats['count']}) vs gru mean "
                f"{cast(float, gru_stats['mean']):.4f} "
                f"CI [{cast(float, gru_ci[0]):.4f}, {cast(float, gru_ci[1]):.4f}]",
            )
        else:
            verdict["G4"] = _gate(
                None, "no LANL star_tgn rows yet; run paper config + star_tgn"
            )
    else:
        verdict["G4"] = _gate(None, "LANL per-seed metrics missing")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(verdict, indent=2), encoding="utf-8")
    for gate in ("G1", "G2", "G3", "G4"):
        payload = verdict.get(gate)
        assert isinstance(payload, dict)
        typer.echo(f"{gate}: {payload['status']} -- {payload['detail']}")
    typer.echo(f"wrote {out}")


if __name__ == "__main__":
    app()
