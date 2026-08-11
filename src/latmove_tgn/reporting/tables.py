"""Consistent CSV, Markdown, and LaTeX research tables."""

import csv
from collections import defaultdict
from pathlib import Path


def _number(value: object) -> float:
    if not isinstance(value, (int, float)):
        raise ValueError(f"expected numeric table value, got {value!r}")
    return float(value)


def mark_best_rows(
    rows: list[dict[str, object]],
) -> list[dict[str, object]]:
    """Mark higher-is-better F1 and lower-is-better false-alert leaders."""

    marked = [dict(row) for row in rows]
    groups: dict[tuple[object, object], list[dict[str, object]]] = defaultdict(list)
    for row in marked:
        groups[(row.get("dataset_name"), row.get("alert_budget_per_million"))].append(
            row
        )
    for group in groups.values():
        best_f1 = max(_number(row["f1_mean"]) for row in group)
        best_false = min(_number(row["false_alerts_mean"]) for row in group)
        for row in group:
            row["best_f1"] = _number(row["f1_mean"]) == best_f1
            row["best_false_alerts"] = (
                _number(row["false_alerts_mean"]) == best_false
            )
    return marked


def _format(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.6f}"
    if isinstance(value, list):
        return ",".join(str(item) for item in value)
    return str(value)


def _mean_sd(row: dict[str, object], metric: str, digits: int = 4) -> str:
    mean = _number(row[f"{metric}_mean"])
    standard_deviation = _number(row[f"{metric}_std"])
    return f"{mean:.{digits}f} ± {standard_deviation:.{digits}f}"


def write_comparison_tables(
    rows: list[dict[str, object]],
    output_dir: Path,
) -> None:
    """Write one logical table in three publication-friendly formats."""

    output_dir.mkdir(parents=True, exist_ok=True)
    marked = mark_best_rows(rows)
    if not marked:
        raise ValueError("comparison table requires at least one row")
    columns = list(marked[0])
    with (output_dir / "comparison.csv").open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(marked)

    markdown = [
        "| " + " | ".join(columns) + " |",
        "|" + "|".join("---" for _ in columns) + "|",
    ]
    markdown.extend(
        "| " + " | ".join(_format(row[column]) for column in columns) + " |"
        for row in marked
    )
    (output_dir / "comparison.md").write_text(
        "\n".join(markdown) + "\n",
        encoding="utf-8",
    )

    escaped_columns = [column.replace("_", r"\_") for column in columns]
    latex = [
        r"\begin{tabular}{" + "l" * len(columns) + "}",
        r"\toprule",
        " & ".join(escaped_columns) + r" \\",
        r"\midrule",
    ]
    latex.extend(
        " & ".join(
            _format(row[column]).replace("_", r"\_") for column in columns
        )
        + r" \\"
        for row in marked
    )
    latex.extend((r"\bottomrule", r"\end{tabular}"))
    (output_dir / "comparison.tex").write_text(
        "\n".join(latex) + "\n",
        encoding="utf-8",
    )


def write_paper_comparison_tables(
    rows: list[dict[str, object]],
    output_dir: Path,
) -> None:
    """Write a compact five-model table with paper-friendly mean ± SD cells."""

    model_order = {
        name: index
        for index, name in enumerate(
            ("rarity", "isolation_forest", "gru", "graphsage", "tgn")
        )
    }
    primary_models = set(model_order)
    compact = []
    for row in rows:
        if row["model_name"] not in primary_models:
            continue

        compact.append(
            {
                "dataset": row["dataset_name"],
                "configured_validation_alert_target_per_million": row[
                    "configured_alert_budget_per_million"
                ],
                "model": row["model_name"],
                "average_precision": _mean_sd(row, "average_precision"),
                "precision": _mean_sd(row, "precision"),
                "recall": _mean_sd(row, "recall"),
                "f1": _mean_sd(row, "f1"),
                "false_alerts_per_million": _mean_sd(row, "false_alerts", 1),
                "runtime_seconds": _mean_sd(row, "runtime_seconds", 2),
                "memory_delta_mib": _mean_sd(row, "memory_delta_mb", 2),
            }
        )
    if not compact:
        raise ValueError("paper comparison requires at least one primary model")
    compact.sort(
        key=lambda row: (
            str(row["dataset"]),
            int(_number(row["configured_validation_alert_target_per_million"])),
            model_order[str(row["model"])],
        )
    )
    output_dir.mkdir(parents=True, exist_ok=True)
    columns = list(compact[0])
    with (output_dir / "paper_comparison.csv").open(
        "w",
        encoding="utf-8",
        newline="",
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(compact)

    markdown = [
        "| " + " | ".join(columns) + " |",
        "|" + "|".join("---" for _ in columns) + "|",
    ]
    markdown.extend(
        "| " + " | ".join(str(row[column]) for column in columns) + " |"
        for row in compact
    )
    (output_dir / "paper_comparison.md").write_text(
        "\n".join(markdown) + "\n",
        encoding="utf-8",
    )

    escaped_columns = [column.replace("_", r"\_") for column in columns]
    latex = [
        r"\begin{tabular}{lllrrrrrrr}",
        r"\toprule",
        " & ".join(escaped_columns) + r" \\",
        r"\midrule",
    ]
    for row in compact:
        values = [
            str(row[column])
            .replace("_", r"\_")
            .replace("±", r"$\pm$")
            for column in columns
        ]
        latex.append(" & ".join(values) + r" \\")
    latex.extend((r"\bottomrule", r"\end{tabular}"))
    (output_dir / "paper_comparison.tex").write_text(
        "\n".join(latex) + "\n",
        encoding="utf-8",
    )


def write_csv(
    rows: list[dict[str, object]],
    path: Path,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("status\nunavailable\n", encoding="utf-8")
        return
    columns = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
