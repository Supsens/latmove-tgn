"""Render paper UI figures from a recovered inject chain (Warp tokens)."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, FancyArrowPatch, Rectangle

FIG = Path(__file__).resolve().parents[1] / "artifacts" / "lanl-slice" / "figures"

CANVAS = "#161615"
SURFACE = "#1c1c1b"
PARCHMENT = "#faf9f6"
ASH = "#afaeac"
STONE = "#868584"
EARTH = "#353534"
ALERT = "#c45c26"
LINE = "#3a3a38"

HOSTS = ["C17693", "C12055", "C3401", "C61", "C11321", "C723"]
RISKS = [0.41, 0.46, 0.44, 0.48, 0.47]
TIMES = [150920, 150958, 151012, 151071, 151140]


def _panel(ax, x, y, w, h):
    ax.add_patch(Rectangle((x, y), w, h, facecolor=SURFACE, edgecolor=LINE, linewidth=0.8))


def render_console() -> None:
    fig, ax = plt.subplots(figsize=(13.2, 7.2), dpi=160)
    ax.set_xlim(0, 1320)
    ax.set_ylim(0, 720)
    ax.axis("off")
    fig.patch.set_facecolor(CANVAS)
    ax.set_facecolor(CANVAS)

    ax.add_patch(Rectangle((0, 640), 1320, 80, facecolor=CANVAS, edgecolor=LINE, linewidth=0.6))
    ax.text(24, 692, "LANL  ·  TGN", color=STONE, fontsize=8, fontfamily="sans-serif")
    ax.text(24, 668, "Temporal graph IDS", color=PARCHMENT, fontsize=14)
    ax.text(24, 650, "Hosts as nodes. Time-ordered edges. Path is the output.", color=ASH, fontsize=8)

    for i, (lab, col, fill) in enumerate(
        [
            ("Replay", ASH, EARTH),
            ("Pause", STONE, CANVAS),
            ("Inject lateral movement", ALERT, CANVAS),
            ("Reset", STONE, CANVAS),
        ]
    ):
        x = 720 + i * 145
        ax.add_patch(FancyBboxPatch((x, 658), 136, 28, boxstyle="round,pad=0.4,rounding_size=4", facecolor=fill, edgecolor=ALERT if "Inject" in lab else LINE, linewidth=0.9))
        ax.text(x + 68, 672, lab, color=col, fontsize=7.5, ha="center", va="center")

    # events
    _panel(ax, 0, 0, 320, 640)
    ax.text(16, 616, "EVENTS", color=STONE, fontsize=8)
    rows = [("t", "src", "dst", "risk")] + [
        (str(TIMES[i]), HOSTS[i], HOSTS[i + 1], f"{RISKS[i]:.2f}") for i in range(5)
    ] + [("151201", "C4", "C19", "0.02"), ("151188", "C88", "C2", "0.01")]
    for i, row in enumerate(rows):
        y = 590 - i * 28
        color = ALERT if i and i <= 5 else (STONE if i == 0 else PARCHMENT)
        if 1 <= i <= 5:
            ax.add_patch(Rectangle((0, y - 10), 3, 24, facecolor=ALERT))
        ax.text(16, y, row[0], color=STONE, fontsize=7.5, fontfamily="monospace")
        ax.text(80, y, row[1], color=color, fontsize=7.5, fontfamily="monospace")
        ax.text(170, y, row[2], color=color, fontsize=7.5, fontfamily="monospace")
        ax.text(270, y, row[3], color=color, fontsize=7.5, fontfamily="monospace")

    # path
    ax.add_patch(Rectangle((320, 0), 640, 640, facecolor=CANVAS, edgecolor=LINE, linewidth=0.6))
    ax.text(340, 616, "RECONSTRUCTED PATH  ·  LEFT FOOTHOLD, RIGHT LATEST HOP", color=STONE, fontsize=8)
    xs = [380 + i * 105 for i in range(6)]
    y = 360
    for i in range(5):
        ax.annotate("", xy=(xs[i + 1] - 18, y), xytext=(xs[i] + 18, y), arrowprops=dict(arrowstyle="-|>", color=ALERT, lw=1.6))
        ax.text((xs[i] + xs[i + 1]) / 2, y + 28, f"hop {i+1}  ·  {RISKS[i]:.2f}", color=ASH, fontsize=7, ha="center", fontfamily="monospace")
        ax.text((xs[i] + xs[i + 1]) / 2, y - 48, f"t={TIMES[i]}", color=STONE, fontsize=6.5, ha="center", fontfamily="monospace")
    for i, h in enumerate(HOSTS):
        r = 16 if i in (0, 5) else 13
        ax.add_patch(Circle((xs[i], y), r, facecolor=SURFACE, edgecolor=ALERT, linewidth=1.6 if i in (0, 5) else 1.1))
        ax.text(xs[i], y - 1, str(i + 1), color=PARCHMENT, fontsize=8, ha="center", va="center", fontfamily="monospace")
        ax.text(xs[i], y - 78, h, color=PARCHMENT, fontsize=8, ha="center", fontfamily="monospace")
        if i == 0:
            ax.text(xs[i], y + 52, "foothold", color=STONE, fontsize=7.5, ha="center")
        if i == 5:
            ax.text(xs[i], y + 52, "current", color=ALERT, fontsize=7.5, ha="center")

    # alert
    _panel(ax, 960, 0, 360, 640)
    ax.text(976, 616, "ALERT", color=STONE, fontsize=8)
    ax.text(976, 580, " → ".join(HOSTS), color=PARCHMENT, fontsize=8, fontfamily="monospace", wrap=True)
    ax.text(976, 548, "Delay 220s  ·  threshold 0.39", color=ASH, fontsize=8)
    ax.text(976, 512, "#   src        dst        risk", color=STONE, fontsize=7.5, fontfamily="monospace")
    for i in range(5):
        ax.text(976, 488 - i * 22, f"{i+1}   {HOSTS[i]:<9} {HOSTS[i+1]:<9} {RISKS[i]:.2f}", color=PARCHMENT, fontsize=7.5, fontfamily="monospace")
    ax.text(
        976,
        340,
        "Path C17693 → … → C723 (5 hops) over 220s.\nPeak risk 0.48 on C61 → C11321.\nHop count ≥ 3 with rising scores is\nconsistent with lateral movement.",
        color=ASH,
        fontsize=8,
        va="top",
    )
    ax.text(976, 40, "nodes 9954\nevents 395706\ncheckpoint yes", color=STONE, fontsize=7.5, fontfamily="monospace")

    fig.tight_layout(pad=0)
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / "ui_console.png", facecolor=CANVAS, bbox_inches="tight", pad_inches=0)
    plt.close(fig)

    # crop-like extras: path only and events+alert
    fig, ax = plt.subplots(figsize=(11, 3.2), dpi=160)
    ax.set_xlim(0, 1100)
    ax.set_ylim(0, 320)
    ax.axis("off")
    fig.patch.set_facecolor(CANVAS)
    ax.set_facecolor(CANVAS)
    ax.text(20, 290, "Reconstructed path", color=STONE, fontsize=9)
    xs = [80 + i * 180 for i in range(6)]
    y = 160
    for i in range(5):
        ax.annotate("", xy=(xs[i + 1] - 22, y), xytext=(xs[i] + 22, y), arrowprops=dict(arrowstyle="-|>", color=ALERT, lw=1.8))
        ax.text((xs[i] + xs[i + 1]) / 2, y + 36, f"hop {i+1} · {RISKS[i]:.2f}", color=ASH, fontsize=8, ha="center", fontfamily="monospace")
    for i, h in enumerate(HOSTS):
        ax.add_patch(Circle((xs[i], y), 18, facecolor=SURFACE, edgecolor=ALERT, linewidth=1.6))
        ax.text(xs[i], y, str(i + 1), color=PARCHMENT, ha="center", va="center", fontsize=9, fontfamily="monospace")
        ax.text(xs[i], y - 50, h, color=PARCHMENT, ha="center", fontsize=9, fontfamily="monospace")
    fig.savefig(FIG / "ui_path.png", facecolor=CANVAS, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.2, 6.2), dpi=160)
    ax.set_xlim(0, 420)
    ax.set_ylim(0, 520)
    ax.axis("off")
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)
    ax.text(20, 490, "ALERT", color=STONE, fontsize=9)
    ax.text(20, 455, "C17693 → C12055 → C3401 →\nC61 → C11321 → C723", color=PARCHMENT, fontsize=10, fontfamily="monospace")
    ax.text(20, 400, "Delay 220s · threshold 0.39", color=ASH, fontsize=9)
    for i in range(5):
        ax.text(20, 360 - i * 28, f"{i+1}  {HOSTS[i]} → {HOSTS[i+1]}   {RISKS[i]:.2f}", color=PARCHMENT, fontsize=9, fontfamily="monospace")
    ax.text(20, 80, "Path over 220s. Peak risk 0.48.\nFive hops: treat as lateral movement,\nnot a single logon.", color=ASH, fontsize=9)
    fig.savefig(FIG / "ui_alert.png", facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)


def render_architecture_png() -> None:
    fig, ax = plt.subplots(figsize=(11.2, 4.6), dpi=180)
    ax.set_xlim(0, 1120)
    ax.set_ylim(0, 460)
    ax.axis("off")
    fig.patch.set_facecolor("#faf9f6")
    boxes = [
        (30, 200, 200, 140, "LANL logs", "auth · flows · redteam\nhosts = nodes\nevents = timed edges"),
        (280, 200, 210, 140, "Time-ordered graph", "src, dst, t, features\nchronological split\nno global file dt"),
        (540, 190, 230, 160, "Compact TGN", "GRU memory\ntime encoding\nlast-neighbor embed\nedge risk score"),
        (820, 200, 270, 140, "Detect + path", "val threshold (FPR ≤ 5%)\ntime-respecting walk\nfoothold → current hop"),
    ]
    for x, y, w, h, title, body in boxes:
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=6", facecolor="white", edgecolor="#353534", linewidth=1.1))
        ax.text(x + 14, y + h - 28, title, fontsize=11, fontweight="bold", color="#161615")
        ax.text(x + 14, y + h - 52, body, fontsize=9, color="#444", va="top")
    for x in (230, 490, 770):
        ax.annotate("", xy=(x + 50, 270), xytext=(x, 270), arrowprops=dict(arrowstyle="-|>", color="#353534", lw=1.3))
    ax.add_patch(FancyBboxPatch((30, 40), 1060, 120, boxstyle="round,pad=0.4,rounding_size=6", facecolor="white", edgecolor="#353534", linewidth=1.1))
    ax.text(48, 132, "Analyst console", fontsize=11, fontweight="bold")
    ax.text(48, 100, "Replay  ·  inject 5-hop chain  ·  numbered L→R path  ·  alert list with delay", fontsize=9, color="#444")
    ax.text(48, 68, "Paper metrics: Kaggle 14,007-node slice. Live demo: local 9,954-node checkpoint.", fontsize=8, color="#666")
    ax.set_title("Temporal graph IDS architecture", loc="left", fontsize=13, pad=8, color="#161615")
    fig.tight_layout()
    fig.savefig(FIG / "architecture.png", facecolor="#faf9f6", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    render_console()
    render_architecture_png()
    print("wrote UI + architecture pngs in", FIG)
