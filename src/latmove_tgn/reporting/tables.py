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
