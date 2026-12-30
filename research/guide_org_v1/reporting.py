"""Render the held-out GUIDE result artifacts into a standalone paper addendum."""

import csv
import json
from collections.abc import Iterable, Sequence
from itertools import combinations
from pathlib import Path

_NAMES = {
    "logistic": "Logistic regression",
    "static_xgb": "Static XGBoost",
    "history_xgb": "History XGBoost",
    "static_mlp": "Static neural",
    "temporal_gnn": "Temporal graph neural",
}
_Row = dict[str, str]


def _read(out_dir: Path, table: str) -> list[_Row]:
    with (out_dir / f"{table}.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def _name(arm: str) -> str:
    return _NAMES.get(arm, arm.replace("_", " "))


def _value(row: _Row, key: str) -> float | None:
    return float(row[key]) if row[key] else None


def _point(row: _Row, key: str, missing: str = "—") -> str:
    value = _value(row, key)
    return f"{value:.4f}" if value is not None else missing


def _count(row: _Row, key: str) -> str:
    return f"{int(row[key]):,}"


def _table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    return [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def _rank(comparison: list[_Row], key: str, title: str) -> str:
    values = [(row["arm"], float(row[key])) for row in comparison if row[key]]
    if not values:
        return f"{title} was unavailable."
    title = title[:1].lower() + title[1:]
    maximum = max(value for _, value in values)
    leaders = [_name(arm) for arm, value in values if value == maximum]
    if len(leaders) == 1:
        return f"{leaders[0]} had the highest {title} ({maximum:.4f})."
    return f"The highest {title} ({maximum:.4f}) was tied: {', '.join(leaders)}."


def _reversals(comparison: list[_Row]) -> list[str]:
    findings = []
    for first, second in combinations(comparison, 2):
        first_ap, second_ap = _value(first, "ap"), _value(second, "ap")
        if first_ap is None or second_ap is None or first_ap == second_ap:
            continue
        top, other = (first, second) if first_ap > second_ap else (second, first)
        top_precision = _value(top, "competitive_precision")
        other_precision = _value(other, "competitive_precision")
        if (
            top_precision is not None
            and other_precision is not None
            and top_precision < other_precision
        ):
            findings.append(
                f"- **Competitive-workload reversal:** {_name(other['arm'])} "
                f"({other_precision:.4f}) exceeded {_name(top['arm'])} "
                f"({top_precision:.4f}) in competitive precision despite having lower pooled AP."
            )
    return findings


def _interval(row: _Row) -> tuple[str, str]:
    lower, upper = _value(row, "ci_lower"), _value(row, "ci_upper")
    if lower is None or upper is None:
        return "—", "Unavailable"
    if lower > 0:
        direction = "Above zero"
    elif upper < 0:
        direction = "Below zero"
    else:
        direction = "Includes zero"
    return f"[{lower:+.5f}, {upper:+.5f}]", direction


def _graph_claim(uncertainty: list[_Row]) -> str:
    for row in uncertainty:
        if (row["left"], row["right"]) == ("temporal_gnn", "history_xgb"):
            delta, lower, upper = (_value(row, key) for key in ("estimate", "ci_lower", "ci_upper"))
            if delta is None or lower is None or upper is None:
                break
            if delta > 0 and lower > 0:
                return (
                    "For graph vs. history XGBoost, the paired interval is above zero. "
                    "This meets the protocol's criterion for a graph-over-history gain in pooled "
                    "AP on this sample; it is not evidence of general or operational superiority."
                )
            direction = "is below zero" if upper < 0 else "includes zero"
            if lower > 0:
                direction = "is above zero but the point estimate is not positive"
            return (
                f"For graph vs. history XGBoost, the paired interval {direction}; the "
                "protocol does not support a graph-superiority claim over the history tree."
            )
    return "No paired interval was available to support a graph-vs-history XGBoost claim."


def _tex(comparison: list[_Row], test: _Row) -> str:
    escape = str.maketrans({char: "\\" + char for char in "&%$#_{}"})
    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\begin{tabular}{lrrrrr}",
        r"\hline",
        r"Model & AP & AUROC & Macro AP & Comp. P & Comp. R \\",
        r"\hline",
    ]
    keys = ("ap", "auroc", "macro_ap", "competitive_precision", "competitive_recall")
    for row in comparison:
        cells = [_name(row["arm"]).translate(escape), *(_point(row, key, "--") for key in keys)]
        lines.append(" & ".join(cells) + r" \\")
    lines.extend(
        [
            r"\hline",
            r"\end{tabular}",
            rf"\caption{{GUIDE retrospective triage on {_count(test, 'labeled_incidents')} "
            rf"labeled held-out incidents in {_count(test, 'labeled_orgs')} organizations. "
            r"Macro AP weights equally the organizations with both classes. Competitive "
            r"precision (P) and recall (R) use organization--UTC shifts with more than "
            r"five candidates. This is incident triage, not path reconstruction.}",
            r"\label{tab:guide-org-v1}",
            r"\end{table}",
        ]
    )
    return "\n".join(lines) + "\n"


def write_report(out_dir: Path) -> None:
    """Render evaluation tables and provenance already present in an experiment directory."""
    comparison = _read(out_dir, "comparison")
    lateral = _read(out_dir, "lateral")
    uncertainty = _read(out_dir, "uncertainty")
    cohort = _read(out_dir, "cohort")
    receipt = json.loads((out_dir / "receipt.json").read_text(encoding="utf-8"))
    test = next(row for row in cohort if row["split"] == "test")
    eligible, observed, positives = (
        int(test[key]) for key in ("labeled_incidents", "observed_incidents", "positives")
    )
    if (
        not comparison
        or not 0 <= positives <= eligible <= observed
        or not eligible
        or receipt.get("observations_scored", observed) != observed
        or any(
            int(row["incidents"]) != eligible or int(row["positives"]) != positives
            for row in comparison
        )
    ):
        raise ValueError("test cohort counts do not match the evaluation or prediction receipt")
    prevalence = f"{positives:,}/{eligible:,} positive ({positives / eligible:.2%})"
    source, fit, observations = (receipt[key] for key in ("source", "fit", "observations"))
    point = comparison[0]
    lines = [
        "# GUIDE addendum: incident triage in held-out organizations",
        "",
        "Exploratory retrospective experiment on the locked, bounded publisher-order slice of "
        "`GUIDE_Train.csv`. Each arm ranked the same eligible incidents using their first alert "
        "observed in that slice. The organization holdout did not use a global "
        "forward-time split. A true-positive incident grade is the target. The evaluation "
        "reports no host-to-host path recovery or prospective detection metrics.",
        "",
        f"The scored test cohort had **{prevalence}** from "
        f"{_count(test, 'labeled_orgs')} organizations. "
        f"{observed - eligible:,} observed test incidents lacked an eligible grade; "
        "they were scored and kept in the feature histories but were excluded from metrics "
        "and retrospective review queues.",
        "",
        "## Cohort and history coverage",
        "",
        *_table(
            (
                "Split",
                "Observed",
                "Eligible",
                "Positive",
                "Observed orgs",
                "Eligible orgs",
                "Device history",
                "Account history",
                "Any history",
            ),
            (
                [
                    row["split"],
                    *(
                        _count(row, key)
                        for key in (
                            "observed_incidents",
                            "labeled_incidents",
                            "positives",
                            "observed_orgs",
                            "labeled_orgs",
                            "device_history",
                            "account_history",
                            "any_history",
                        )
                    ),
                ]
                for row in cohort
            ),
        ),
        "",
        "History counts use all observations in each split, with strictly earlier sampled "
        "incidents scoped to the same organization. They are not counts of confirmed attack links.",
        "",
        "## Matched ranking and fixed-budget workload",
        "",
        _rank(comparison, "ap", "Pooled AP"),
        _rank(comparison, "macro_ap", "Macro AP"),
        f"Pooled AP is primary. Macro AP weights equally the "
        f"{_count(point, 'macro_ap_organizations')} held-out organizations with both classes.",
        "",
        "The review simulation selected at most five candidates per organization per UTC "
        "eight-hour shift after the shift closed. Small queues count in the all-shift totals; "
        "competitive shifts contain more than five labeled candidates. "
        "This is not an online alert policy.",
        "",
        *_table(
            (
                "Arm",
                "AP",
                "AUROC",
                "Macro AP",
                "All hits/reviews",
                "All precision",
                "All recall",
                "Comp. hits/reviews",
                "Comp. precision",
                "Comp. recall",
            ),
            (
                [
                    _name(row["arm"]),
                    *(_point(row, key) for key in ("ap", "auroc", "macro_ap")),
                    f"{_count(row, 'hits')}/{_count(row, 'reviewed')}",
                    _point(row, "precision"),
                    _point(row, "recall"),
                    f"{_count(row, 'competitive_hits')}/{_count(row, 'competitive_reviewed')}",
                    _point(row, "competitive_precision"),
                    _point(row, "competitive_recall"),
                ]
                for row in comparison
            ),
        ),
        "",
        f"Coverage: {_count(point, 'shifts')} nonempty labeled shifts. "
        f"Competitive subset: {_count(point, 'competitive_shifts')} shifts, "
        f"{_count(point, 'competitive_incidents')} candidates and "
        f"{_count(point, 'competitive_positives')} positives.",
        "",
        *_reversals(comparison),
        "",
        "## Paired uncertainty",
        "",
        "The 95% percentile intervals describe organization-cluster bootstrap uncertainty "
        "in pooled AP differences (500 paired draws, seed 20261125). Draws without both "
        "classes were excluded. These are descriptive, not evidence of broader transfer.",
        "",
        *_table(
            (
                "Contrast (left minus right)",
                "AP difference",
                "95% interval",
                "Valid draws",
                "Direction",
            ),
            (
                [
                    f"{_name(row['left'])} - {_name(row['right'])}",
                    _point(row, "estimate"),
                    _interval(row)[0],
                    f"{row['valid_draws']}/{row['draws']}",
                    _interval(row)[1],
                ]
                for row in uncertainty
            ),
        ),
        "",
        _graph_claim(uncertainty),
        "",
        "## Lateral-category subset",
        "",
        "This subset consists of incidents whose first observed alert includes the lateral "
        "movement category. AP ranks those incidents; the review counts use the already "
        "selected all-incident queue with no second budget. A true-positive grade does not "
        "confirm a lateral hop.",
        "",
        *_table(
            ("Arm", "Candidates", "Positive", "AP", "Hits/reviews", "Recall"),
            (
                [
                    _name(row["arm"]),
                    _count(row, "incidents"),
                    _count(row, "positives"),
                    _point(row, "ap"),
                    f"{_count(row, 'hits')}/{_count(row, 'reviewed')}",
                    _point(row, "recall"),
                ]
                for row in lateral
            ),
        ),
        "",
        "## Limits and provenance",
        "",
        "The bounded slice can omit earlier alerts or later evidence. Reported timestamps "
        "are noised and there is no separate evidence availability clock. These results "
        "do not establish prospective performance, novel attack-family transfer, "
        "path reconstruction, or deployment effectiveness.",
        "",
    ]
    if source.get("row_count") is not None:
        lines.append(f"- Source rows (CSV data records): {source['row_count']:,}.")
    if source.get("source_uri"):
        lines.append(f"- Source: [versioned GUIDE release]({source['source_uri']}).")
    if observations.get("valid_observation_rows") is not None:
        lines.append(f"- Rows usable for observations: {observations['valid_observation_rows']:,}.")
    if fit.get("gpu_name") or fit.get("neural_device"):
        lines.append(f"- Neural fit device: {fit.get('gpu_name') or fit['neural_device']}.")
    lines.extend(
        [
            f"- Protocol SHA-256: `{receipt['protocol_sha256']}`.",
            f"- Locked prediction ledger SHA-256: `{receipt['predictions_sha256']}`.",
            "- Audit artifacts: [comparison](comparison.csv), [per organization](per_org.csv), "
            "[cohort](cohort.csv), [lateral subset](lateral.csv), [uncertainty](uncertainty.csv), "
            "[run receipt](receipt.json).",
        ]
    )
    (out_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (out_dir / "guide_table.tex").write_text(_tex(comparison, test), encoding="utf-8", newline="\n")
