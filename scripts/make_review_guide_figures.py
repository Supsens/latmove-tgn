"""Generate simple explainer diagrams for the Phase-I review guide PDF."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "demo"
OUT.mkdir(exist_ok=True)

NAVY = "#0f2744"
TEAL = "#0e7490"
AMBER = "#d97706"
RED = "#dc2626"
GREEN = "#047857"
SLATE = "#475569"
LIGHT = "#f1f5f9"
GRID = "#cbd5e1"

plt.rcParams["font.family"] = "DejaVu Sans"


def rounded(ax, x, y, w, h, text, *, fc="#ffffff", ec=NAVY, tc=NAVY, size=10, weight="bold", lw=1.6, radius=0.02):
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.008,rounding_size={radius}",
        linewidth=lw, edgecolor=ec, facecolor=fc, zorder=2,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
            fontsize=size, color=tc, fontweight=weight, zorder=3, linespacing=1.3)
    return patch


def arrow(ax, x1, y1, x2, y2, *, color=TEAL, lw=1.8, style="-|>", ls="-", rad=0.0):
    ax.add_patch(FancyArrowPatch(
        (x1, y1), (x2, y2), arrowstyle=style, mutation_scale=13,
        linewidth=lw, color=color, linestyle=ls, zorder=1,
        connectionstyle=f"arc3,rad={rad}",
    ))


def save(fig, name):
    path = OUT / name
    fig.savefig(path, dpi=220, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(path)


# ---------------------------------------------------------------- attack chain
def attack_chain():
    hosts = [
        ("EXT-01", "external foothold", RED),
        ("WEB-01", "web server", AMBER),
        ("APP-01", "application", AMBER),
        ("FILE-01", "file server", AMBER),
        ("DC-01", "domain controller", RED),
        ("SRV-ADMIN", "admin server", RED),
        ("DC-02", "second DC", RED),
    ]
    labels = ["Logon\n0.91", "SMB\n0.88", "SMB\n0.84", "ServiceCreate\n0.93", "DCSync\n0.95", "RDP\n0.90"]
    fig, ax = plt.subplots(figsize=(12.2, 3.25))
    ax.set_xlim(0, 12.2); ax.set_ylim(0, 3.25); ax.axis("off")
    ax.text(0.15, 3.02, "One suspicious path, many ordinary-looking logins", fontsize=15,
            fontweight="bold", color=NAVY, va="top")
    ax.text(0.15, 2.66, "Each authentication is a directed, time-stamped edge. Alone it looks normal; the ordered chain is the signal.",
            fontsize=9.2, color=SLATE, va="top")
    xs = [0.45 + i * 1.72 for i in range(len(hosts))]
    y = 1.10
    for i, ((name, role, color), x) in enumerate(zip(hosts, xs)):
        rounded(ax, x, y, 1.28, 0.82, f"{name}\n", fc="#fff", ec=color, tc=color, size=9.5)
        ax.text(x + 0.64, y + 0.30, role, ha="center", va="center", fontsize=6.8, color=SLATE)
        if i < len(hosts) - 1:
            arrow(ax, x + 1.28, y + 0.41, x + 1.72, y + 0.41, color=AMBER if i < 3 else RED, lw=2.0)
            ax.text(x + 1.50, y + 0.67, labels[i], ha="center", va="bottom", fontsize=7.0,
                    color=SLATE, fontweight="bold")
    ax.text(0.15, 0.40, "Illustrative scores from the demo replay. In the real experiment, each event receives one finite score in [0, 1] before the batch state is updated.",
            fontsize=7.6, color=SLATE, style="italic")
    save(fig, "guide_attack_chain.png")


# ---------------------------------------------------------------- hybrid diagram
def hybrid():
    fig, ax = plt.subplots(figsize=(12.2, 6.0))
    ax.set_xlim(0, 12.2); ax.set_ylim(0, 6.0); ax.axis("off")
    ax.text(0.2, 5.72, "STAR-TGN Hybrid: two frozen experts + a learned gate + bounded risk", fontsize=15,
            fontweight="bold", color=NAVY, va="top")
    ax.text(0.2, 5.37, "The proposed Phase-II model. Experts are frozen first; the gate and risk mechanism must earn any gain over plain averaging.",
            fontsize=8.8, color=SLATE, va="top")

    # experts
    rounded(ax, 0.25, 3.55, 2.55, 1.25, "Graph expert\n(TGN / temporal attention)\n\npG = anomaly score",
            fc="#e0f2fe", ec=TEAL, tc=NAVY, size=8.8)
    rounded(ax, 0.25, 2.05, 2.55, 1.25, "Sequence expert\n(per-source GRU)\n\npS = anomaly score",
            fc="#ccfbf1", ec=GREEN, tc=NAVY, size=8.8)
    ax.text(1.52, 1.72, "frozen weights  ·  no label access", ha="center", fontsize=7.2, color=SLATE, style="italic")

    # gate
    rounded(ax, 4.35, 2.55, 3.05, 2.25,
            "STAR fusion head\n\ninputs:  pG, pS, roles,\npast path context,\nsource / destination risk,\nflow coverage\n\n"
            "learned gate  a = sigmoid(MLP)\nfinal score  p = a·pG + (1−a)·pS",
            fc="#eef2ff", ec="#4f46e5", tc=NAVY, size=8.2)
    # risk
    rounded(ax, 8.45, 2.55, 3.45, 2.25,
            "Selective risk state\n\nseed only when BOTH experts\nexceed their 95th percentile\n\n"
            "decay  exp(−Δt / 1800 s)\npropagation  0.8 × source risk\n\ncommit after the timestamp",
            fc="#fff7ed", ec=AMBER, tc=NAVY, size=8.2)

    arrow(ax, 2.80, 4.18, 4.35, 4.18, color=TEAL)
    arrow(ax, 2.80, 2.68, 4.35, 2.68, color=GREEN)
    arrow(ax, 7.40, 3.68, 8.45, 3.68, color=AMBER)
    ax.text(7.92, 3.86, "risk features", ha="center", fontsize=7.0, color=AMBER, fontweight="bold")
    arrow(ax, 9.1, 2.55, 6.9, 2.15, color=SLATE, lw=1.4, ls="--", rad=-0.18)
    ax.text(8.0, 2.02, "after scoring: seed / decay / propagate", ha="center", fontsize=6.8, color=SLATE, style="italic")

    # output
    rounded(ax, 4.55, 0.55, 2.65, 1.05, "Event anomaly score p\n\nthreshold → alert / no alert",
            fc="#fef3c7", ec=AMBER, tc=NAVY, size=9.0)
    arrow(ax, 5.88, 2.55, 5.88, 1.60, color=AMBER, lw=2.0)

    ax.text(0.25, 0.42, "Control: identical frozen experts with a fixed 0.5 average. Ablations remove risk, the learned gate, path context, the sequence expert, or flow features.",
            fontsize=7.2, color=SLATE, style="italic")
    save(fig, "guide_hybrid.png")


# ---------------------------------------------------------------- phase plan
def phase_plan():
    fig, ax = plt.subplots(figsize=(12.2, 5.15))
    ax.set_xlim(0, 12.2); ax.set_ylim(0, 5.15); ax.axis("off")
    ax.text(0.2, 4.90, "Phase I built the stage; Phase II runs the controlled experiment", fontsize=15,
            fontweight="bold", color=NAVY, va="top")
    ax.text(0.2, 4.56, "Phase I is complete and already documented. Phase II is a plan, not a claim of measured success.",
            fontsize=8.8, color=SLATE, va="top")

    rounded(ax, 0.20, 3.28, 5.70, 0.92, "PHASE I  ·  COMPLETE\nProblem · literature · prototype · baselines\nimmutable runs · results package · replay dashboard",
            fc="#e0f2fe", ec=TEAL, tc=NAVY, size=8.6)
    rounded(ax, 6.30, 3.28, 5.70, 0.92, "PHASE II  ·  PLANNED\nSTAR hybrid · completed flows · five seeds\nablations · paired uncertainty · paper + final demo",
            fc="#fef3c7", ec=AMBER, tc=NAVY, size=8.6)

    milestones = [
        ("M1", "Protocol &\ncloud setup", 0.35),
        ("M2", "STAR hybrid\n+ selective risk", 2.25),
        ("M3", "Completed-flow\nfeatures", 4.15),
        ("M4", "Five-seed matrix\n+ ablations", 6.05),
        ("M5", "Evidence replay\n+ verification", 7.95),
        ("M6", "Paper +\nfinal demo", 9.85),
    ]
    y = 1.25
    for i, (mid, label, x) in enumerate(milestones):
        rounded(ax, x, y, 1.55, 1.25, f"{mid}\n\n{label}", fc="#ffffff", ec=AMBER, tc=NAVY, size=8.0)
        if i < len(milestones) - 1:
            arrow(ax, x + 1.55, y + 0.62, x + 1.90, y + 0.62, color=AMBER, lw=1.8)
    ax.text(0.25, 0.78, "Acceptance evidence is explicit for every milestone: coverage audit, finite causal scores, no future-flow leakage, complete manifests, artifact-matched replay, and claims that match the evidence.",
            fontsize=7.4, color=SLATE, style="italic")
    save(fig, "guide_phase_plan.png")


# ---------------------------------------------------------------- imbalance
def imbalance():
    fig, ax = plt.subplots(figsize=(12.2, 2.35))
    ax.set_xlim(0, 12.2); ax.set_ylim(0, 2.35); ax.axis("off")
    ax.text(0.2, 2.10, "Why accuracy is the wrong headline", fontsize=14, fontweight="bold", color=NAVY, va="top")
    ax.text(0.2, 1.76, "The selected LANL benchmark is extremely imbalanced: roughly 700 labelled events among 155,700 selected events.",
            fontsize=8.6, color=SLATE, va="top")
    # bar
    ax.add_patch(FancyBboxPatch((0.3, 0.78), 11.6, 0.42, boxstyle="round,pad=0.006,rounding_size=0.015",
                                facecolor="#e2e8f0", edgecolor="#94a3b8", linewidth=1.0))
    ax.add_patch(FancyBboxPatch((0.3, 0.78), 11.6 * 0.0045, 0.42, boxstyle="round,pad=0.006,rounding_size=0.015",
                                facecolor=RED, edgecolor=RED, linewidth=1.0))
    ax.annotate("≈ 0.45% labelled", xy=(0.30 + 11.6 * 0.0045, 1.22), xytext=(1.8, 1.55),
                fontsize=8.0, color=RED, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=RED, lw=1.0))
    ax.text(11.75, 1.00, "99.55% unlabelled", ha="right", va="center", fontsize=8.0, color=SLATE, fontweight="bold")
    ax.text(0.3, 0.48, "A model that predicts \"normal\" for everything scores about 99.55% accuracy and detects nothing. That is why the project reports AP, precision, recall, F1 at a fixed alert budget, and false alerts per million.",
            fontsize=7.4, color=SLATE, style="italic")
    save(fig, "guide_imbalance.png")


if __name__ == "__main__":
    attack_chain()
    hybrid()
    phase_plan()
    imbalance()
