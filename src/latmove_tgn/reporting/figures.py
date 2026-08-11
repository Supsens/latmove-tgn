"""Deterministic paper figures."""

from datetime import UTC, datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.figure import Figure

MODEL_ORDER = (
    "rarity",
    "isolation_forest",
    "gru",
    "graphsage",
    "tgn",
    "tgn_no_time",
    "tgn_no_memory",
    "tgn_no_edge_features",
)
COLORS = {
    "rarity": "#6b7280",
    "isolation_forest": "#f59e0b",
    "gru": "#8b5cf6",
    "graphsage": "#10b981",
    "tgn": "#ef4444",
    "tgn_no_time": "#fb7185",
    "tgn_no_memory": "#fda4af",
    "tgn_no_edge_features": "#fecdd3",
}
FIXED_DATE = datetime(2020, 1, 1, tzinfo=UTC)


def _number(value: object) -> float:
    if not isinstance(value, (int, float)):
        raise ValueError(f"expected numeric figure value, got {value!r}")
    return float(value)


def _save(figure: Figure, base: Path) -> None:
    figure.tight_layout()
    figure.savefig(
        base.with_suffix(".png"),
        dpi=300,
        metadata={"Software": "latmove-tgn"},
    )
    figure.savefig(
        base.with_suffix(".pdf"),
        metadata={
            "Creator": "latmove-tgn",
            "CreationDate": FIXED_DATE,
            "ModDate": FIXED_DATE,
        },
    )
    plt.close(figure)


def _ordered(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    order = {name: index for index, name in enumerate(MODEL_ORDER)}
    return sorted(
        rows,
        key=lambda row: (
            order.get(str(row["model_name"]), len(order)),
            str(row["model_name"]),
        ),
    )


def write_figures(
    rows: list[dict[str, object]],
    output_dir: Path,
) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    ordered = _ordered(rows)
    names = [str(row["model_name"]) for row in ordered]
    x_values = np.arange(len(names))

    figure, axis = plt.subplots(figsize=(max(7, len(names) * 1.2), 4.5))
    width = 0.36
    axis.bar(
        x_values - width / 2,
        [_number(row["f1_mean"]) for row in ordered],
        width,
        label="F1",
        color=[COLORS.get(name, "#2563eb") for name in names],
    )
    axis.bar(
        x_values + width / 2,
        [_number(row["average_precision_mean"]) for row in ordered],
        width,
        label="PR-AUC / AP",
        color="#60a5fa",
    )
    axis.set_ylim(0.0, 1.0)
    axis.set_ylabel("Score")
    axis.set_title("Event detection comparison")
    axis.set_xticks(x_values, names, rotation=25, ha="right")
    axis.legend()
    axis.grid(axis="y", alpha=0.25)
    _save(figure, output_dir / "model_comparison")

    figure, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    axes[0].bar(
        names,
        [_number(row["runtime_seconds_mean"]) for row in ordered],
        color=[COLORS.get(name, "#2563eb") for name in names],
    )
    axes[0].set_title("Runtime")
    axes[0].set_ylabel("Seconds")
    axes[1].bar(
        names,
        [_number(row["memory_delta_mb_mean"]) for row in ordered],
        color=[COLORS.get(name, "#2563eb") for name in names],
    )
    axes[1].set_title("Memory delta")
    axes[1].set_ylabel("MiB")
    for axis in axes:
        axis.tick_params(axis="x", rotation=25)
        axis.grid(axis="y", alpha=0.25)
    _save(figure, output_dir / "runtime_memory")

    ablations = [
        row
        for row in ordered
        if str(row["model_name"]).startswith("tgn")
    ]
    figure, axis = plt.subplots(figsize=(7, 4.2))
    if ablations:
        labels = [str(row["model_name"]) for row in ablations]
        axis.bar(
            labels,
            [_number(row["f1_mean"]) for row in ablations],
            color=[COLORS.get(label, "#ef4444") for label in labels],
        )
        axis.set_ylim(0.0, 1.0)
        axis.tick_params(axis="x", rotation=25)
    else:
        axis.text(0.5, 0.5, "No TGN ablation runs", ha="center", va="center")
        axis.set_xticks([])
    axis.set_title("TGN ablation comparison")
    axis.set_ylabel("F1")
    axis.grid(axis="y", alpha=0.25)
    _save(figure, output_dir / "tgn_ablation")
