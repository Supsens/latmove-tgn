"""Build docs/architecture.pdf from docs/architecture.md with rendered diagrams.

Usage (from repo root):
    .\\.venv\\Scripts\\python.exe scripts/make_architecture_pdf.py

Outputs:
    docs/architecture.pdf
    docs/architecture_figs/figXX_*.png  (diagram assets embedded in the PDF)

Design-review PDF: cover page, document control, manual TOC, styled
headings/tables/code, and matplotlib-rendered architecture figures that
replace the Mermaid blocks in the source markdown.
"""

from __future__ import annotations

import datetime
import pathlib
import re
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = pathlib.Path(__file__).resolve().parents[1]
MD_PATH = ROOT / "docs" / "architecture.md"
FIG_DIR = ROOT / "docs" / "architecture_figs"
PDF_PATH = ROOT / "docs" / "architecture.pdf"

# ----------------------------------------------------------------------------
# Figure rendering (matplotlib, offline, no mermaid CLI needed)
# ----------------------------------------------------------------------------

NAVY = "#1B2A4E"
TEAL = "#0E7C7B"
LIGHT = "#EEF2F7"
EDGE = "#334155"
SUBTLE = "#64748B"

plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8})


def _box(ax, xy, w, h, text, title=None, fill=LIGHT, edge=EDGE, tsize=7.5):
    x, y = xy
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.02,rounding_size=0.06",
        facecolor=fill, edgecolor=edge, linewidth=1.1,
    )
    ax.add_patch(patch)
    if title:
        ax.text(x + w / 2, y + h - 0.14, title, ha="center", va="top",
                fontsize=tsize, weight="bold", color=NAVY)
        ax.text(x + w / 2, y + h / 2 - 0.08, text, ha="center", va="center",
                fontsize=tsize - 0.7, color="#1F2937", wrap=True)
    else:
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center",
                fontsize=tsize - 0.5, color="#1F2937", wrap=True)


def _arrow(ax, p1, p2):
    ax.add_patch(FancyArrowPatch(
        p1, p2, arrowstyle="-|>", mutation_scale=10,
        color=TEAL, linewidth=1.3, shrinkA=1, shrinkB=3,
    ))


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=180, bbox_inches="tight")
    plt.close(fig)


def _fig_header(title, subtitle):
    fig, ax = plt.subplots(figsize=(10, 5.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6)
    ax.axis("off")
    ax.text(0.05, 5.75, title, fontsize=11, weight="bold", color=NAVY, va="top", ha="left")
    ax.text(0.05, 5.45, subtitle, fontsize=8, color=SUBTLE, va="top", ha="left")
    return fig, ax


def fig_pipeline():
    fig, ax = _fig_header("Fig 1 — End-to-end pipeline (run_project.ps1)",
                          "Seven stages: download > preprocess > audit > 72 runs > results > API > dashboard")
    steps = [
        ("LANL archives\nmirror / token", "download_lanl.py\nSHA-256 receipt"),
        ("preprocess_lanl.py\nparse + join + feats", "audit_dataset.py\nfail-closed"),
        ("run_experiments.py\n8 methods x 3 seeds\nx 3 budgets = 72", "build_results.py\ntables + figures"),
        ("FastAPI\nread-only", "Next.js dashboard\ncompare + replay"),
    ]
    # two rows of 4+4 -> flatten to 8 boxes in 2 rows
    flat = [s for pair in steps for s in pair]
    w, h, gapx, gapy = 2.2, 1.35, 0.25, 0.5
    for i, label in enumerate(flat):
        row, col = divmod(i, 4)
        x = 0.2 + col * (w + gapx)
        y = 3.4 - row * (h + gapy)
        title, _, body = label.partition("\n")
        # first line bold-ish as title
        _box(ax, (x, y), w, h, body if body else title,
             title=(title if body else None))
        if col < 3:
            _arrow(ax, (x + w, y + h / 2), (x + w + gapx, y + h / 2))
        elif row == 0:
            _arrow(ax, (x + w / 2, y), (x + w / 2, y - gapy))
    _save(fig, FIG_DIR / "fig01_pipeline.png")


def fig_context():
    fig, ax = _fig_header("Fig 2 — Context diagram (C4 L1)",
                          "No live tap: dashboard and API replay saved artifacts only")
    # actors left, system box right
    _box(ax, (0.2, 3.6), 2.0, 1.1, "Researcher /\nReviewer", title="Actor")
    _box(ax, (0.2, 2.1), 2.0, 1.1, "Developer", title="Actor")
    _box(ax, (0.2, 0.6), 2.0, 1.1, "LANL archives\nmirror + token", title="External")
    # system boundary
    sys = FancyBboxPatch((2.7, 0.4), 4.6, 4.6, boxstyle="round,pad=0.02,rounding_size=0.15",
                         facecolor="#F8FAFC", edgecolor=NAVY, linewidth=1.2, linestyle=(0, (6, 3)))
    ax.add_patch(sys)
    ax.text(5.0, 4.75, "latmove-tgn system boundary", ha="center", fontsize=8,
            style="italic", color=NAVY)
    _box(ax, (3.0, 3.3), 4.0, 1.0, "preprocess / train / evaluate", title="Scripts & pipeline")
    _box(ax, (3.0, 2.0), 4.0, 1.0, "FastAPI app / routes", title="API (read-only)")
    _box(ax, (3.0, 0.75), 4.0, 1.0, "Next.js dashboard/", title="Dashboard")
    _box(ax, (7.7, 2.0), 2.0, 1.1, "Parquet + run dirs\n+ results", title="Artifacts")
    _arrow(ax, (2.2, 4.15), (3.0, 3.8))
    _arrow(ax, (2.2, 2.65), (3.0, 3.5))
    _arrow(ax, (7.0, 3.5), (7.7, 2.6))
    _arrow(ax, (7.0, 1.5), (7.7, 2.3))
    _arrow(ax, (2.2, 1.15), (3.0, 3.4))
    _save(fig, FIG_DIR / "fig02_context.png")


def fig_container():
    fig, ax = _fig_header("Fig 3 — Container diagram (C4 L2)",
                          "Python 3.11 (.venv, uv) + Node 20 dashboard on one review machine")
    mods = ["data.*", "features.*", "models.*", "training.*",
            "evaluation.*", "reporting.*", "api.*"]
    w, h, gap = 1.22, 1.0, 0.14
    y = 3.55
    for i, m in enumerate(mods):
        x = 0.15 + i * (w + gap)
        _box(ax, (x, y), w, h, "layer", title=m, tsize=6.5)
        if i < len(mods) - 1:
            _arrow(ax, (x + w, y + h / 2), (x + w + gap, y + h / 2))
    _box(ax, (0.15, 2.15), 4.7, 1.0, "Cytoscape - Recharts\nQuery - Zod - Vitest", title="dashboard/ Next.js 16", tsize=7)
    _box(ax, (5.15, 2.15), 4.7, 1.0, "train / valid / test\n+ manifest", title="data/processed Parquet", tsize=7)
    _box(ax, (0.15, 0.85), 4.7, 1.0, "72 LANL runs\n+ scenario-runs/", title="artifacts/runs", tsize=7)
    _box(ax, (5.15, 0.85), 4.7, 1.0, "tables / figures\nmanifest.json", title="results/", tsize=7)
    _arrow(ax, (4.85, 2.65), (5.15, 2.65))
    _arrow(ax, (4.85, 1.35), (5.15, 1.35))
    _save(fig, FIG_DIR / "fig03_container.png")


def fig_subset():
    fig, ax = _fig_header("Fig 4 — Chronological subset and half-open splits",
                          "Deterministic enriched case-control: every exact-1 red-team match kept; benign by stride+cap")
    _box(ax, (0.15, 3.3), 2.3, 1.2, "all LogOn events\nchronological", title="auth.txt.gz")
    _box(ax, (0.15, 1.8), 2.3, 1.2, "715 unique keys\n749 raw rows", title="redteam.txt.gz")
    _box(ax, (2.9, 2.55), 2.4, 1.2, "stride + caps\ncausal order kept", title="Selection")
    _box(ax, (5.7, 2.55), 2.0, 1.2, "past-only feats\natomic batches", title="Stream")
    for y0 in (3.9, 2.4):
        _arrow(ax, (2.45, y0), (2.9, 3.15))
    _arrow(ax, (5.3, 3.15), (5.7, 3.15))
    splits = [("t < 115200", "train.parquet"), ("115200-147600", "validation.parquet"), (">= 147600", "test.parquet")]
    for i, (rng, name) in enumerate(splits):
        x = 8.0 - 0.0
        _box(ax, (8.0, 3.9 - i * 1.25), 1.8, 1.05, rng, title=name, tsize=6.5)
    _arrow(ax, (7.7, 3.15), (8.0, 4.1))
    _arrow(ax, (7.7, 3.15), (8.0, 2.9))
    _arrow(ax, (7.7, 3.15), (8.0, 1.65))
    _save(fig, FIG_DIR / "fig04_subset.png")


def fig_invariant():
    fig, ax = _fig_header("Fig 5 — Score-before-observe invariant (per timestamp t)",
                          "Every model scores from state < t, then observes t — enforced by replay_batches")
    steps = [
        ("transform(B)\nread past-only state", "CausalFeatureState"),
        ("score_before_observe\none score in [0,1]", "EventScorer"),
        ("collect scores\nfor all events at t", "Evaluator"),
        ("observe(B)\nadvance counters", "CausalFeatureState"),
        ("observe(B)\nmemory + neighbours", "EventScorer"),
    ]
    w, h = 1.65, 1.5
    y = 2.6
    for i, (body, title) in enumerate(steps):
        x = 0.2 + i * (w + 0.25)
        fill = "#E6F4F1" if i == 1 else LIGHT
        _box(ax, (x, y), w, h, body, title=title, fill=fill, tsize=7)
        if i < len(steps) - 1:
            _arrow(ax, (x + w, y + h / 2), (x + w + 0.25, y + h / 2))
    ax.text(5, 1.9, "t becomes visible only after the whole equal-timestamp batch is scored",
            ha="center", fontsize=8, style="italic", color=TEAL,
            bbox=dict(facecolor="#E6F4F1", edgecolor=TEAL, boxstyle="round,pad=0.3"))
    _save(fig, FIG_DIR / "fig05_invariant.png")


def fig_tgn():
    fig, ax = _fig_header("Fig 6 — Base TGN scorer (src/latmove_tgn/models/tgn.py)",
                          "hidden 32 - GRUCell memory - mean-pooled neighbours (not TGAT) - BCE link loss")
    heads = ["edge\nMessageEncoder\n11 > 32", "source\nmemory\nGRUCell",
             "dest\nmemory\nGRUCell", "time\ncos(Linear\nlog1p d))",
             "neighbour\nmean of\nrecent <=10"]
    for i, hh in enumerate(heads):
        _box(ax, (0.15 + i * 1.95, 3.3), 1.8, 1.3, hh, title=f"head {i+1}", tsize=6.5)
    _box(ax, (2.6, 1.9), 4.6, 0.9, "[src | dst | time | edge | neigh]  size 5x32", title="concat")
    _box(ax, (2.6, 0.85), 4.6, 0.9, "Linear(5*32,32) > ReLU > Linear(32,1)  =  logit(normal)", title="predictor")
    for i in range(5):
        _arrow(ax, (1.05 + i * 1.95, 3.3), (4.9, 2.8))
    _arrow(ax, (4.9, 1.9), (4.9, 1.75))
    ax.text(8.6, 1.3, "anomaly =\n1 - sigmoid", ha="center", fontsize=8, weight="bold",
            color=TEAL, bbox=dict(facecolor="#E6F4F1", edgecolor=TEAL, boxstyle="round,pad=0.3"))
    _arrow(ax, (7.2, 1.3), (8.0, 1.3))
    ax.text(5, 0.35, "observe: message = Tanh(Linear(edge,src,dst,time))  >  GRUCell update per host",
            ha="center", fontsize=7, style="italic", color=SUBTLE)
    _save(fig, FIG_DIR / "fig06_tgn.png")


def fig_startgn():
    fig, ax = _fig_header("Fig 7 — STAR-TGN: TGN + TGAT/TGNN mixture (src/latmove_tgn/models/star_tgn.py)",
                          "RPS risk taint + RSE roles + TPA attention + TIM masking  >  8x32 predictor")
    heads = [("edge + TIM\nmask p=0.5", "E"), ("time\nsame as TGN", "T"),
             ("RSE\n16 role codes", "R"), ("TPA attention\nrecency+risk+role", "TGAT"),
             ("RPS taint\ntau=1800s", "RISK")]
    for i, (body, tag) in enumerate(heads):
        fill = "#E6F4F1" if tag in ("TGAT", "RISK") else LIGHT
        _box(ax, (0.15 + i * 1.95, 3.3), 1.8, 1.3, body, title=tag, fill=fill, tsize=7)
    _box(ax, (1.6, 1.9), 6.6, 0.9, "[mem_src | mem_dst | time | edge | path | role_s | role_d | risk]  8x32", title="concat")
    _box(ax, (1.6, 0.85), 6.6, 0.9, "Linear(8*32,32) > LayerNorm > ReLU > Linear  +  risk logit", title="predictor")
    for i in range(5):
        _arrow(ax, (1.05 + i * 1.95, 3.3), (4.9, 2.8))
    _arrow(ax, (4.9, 1.9), (4.9, 1.75))
    _save(fig, FIG_DIR / "fig07_startgn.png")


def fig_protocol():
    fig, ax = _fig_header("Fig 8 — Leakage-safe experiment protocol (evaluation/evaluator.py)",
                          "Fit train-only > replay context > valid threshold > frozen-weight test replay")
    steps = ["Load Parquet\nModelBatch", "Strip labels\ntrain/valid/test",
             "Fit train only\nAdam lr=0.01", "reset +\nreplay train",
             "Score valid\nchronological", "Select threshold\nper-million",
             "Save ckpt\nfingerprint", "Score test\n+ metrics"]
    w = 1.08
    y = 2.9
    for i, s in enumerate(steps):
        x = 0.1 + i * (w + 0.13)
        _box(ax, (x, y), w, 1.3, s, title=f"S{i+1}", tsize=6.2)
        if i < len(steps) - 1:
            _arrow(ax, (x + w, y + 0.65), (x + w + 0.13, y + 0.65))
    ax.text(5, 1.9, "Threshold reuse: model x seed fitted once (budget 10/M); 100/M and 1000/M derive new rules from frozen scores",
            ha="center", fontsize=7.5, style="italic", color=TEAL,
            bbox=dict(facecolor="#E6F4F1", edgecolor=TEAL, boxstyle="round,pad=0.3"))
    ax.text(5, 1.25, "Fingerprint check: parameter SHA-256 before vs after test replay must match or run fails",
            ha="center", fontsize=7.5, style="italic", color=SUBTLE)
    _save(fig, FIG_DIR / "fig08_protocol.png")


def fig_api():
    fig, ax = _fig_header("Fig 9 — Read-only research API (src/latmove_tgn/api/)",
                          "Every read gated by validate_run + validate_results; trainers never imported")
    _box(ax, (0.2, 3.4), 2.2, 1.2, "72 LANL runs\nscores/paths/ckpt", title="artifacts/runs/")
    _box(ax, (0.2, 1.8), 2.2, 1.2, "tables/figures\nmanifest.json", title="results/")
    _box(ax, (2.9, 2.6), 2.2, 1.2, "validate every\nread", title="Repository")
    _box(ax, (5.6, 2.6), 2.0, 1.2, "/runs /events\n/paths /stream", title="APIRouter")
    _box(ax, (8.0, 2.6), 1.8, 1.2, "RunInfo / Event\nPath / RiskTrail", title="schemas.py")
    _arrow(ax, (2.4, 4.0), (2.9, 3.2))
    _arrow(ax, (2.4, 2.4), (2.9, 2.9))
    _arrow(ax, (5.1, 3.2), (5.6, 3.2))
    _arrow(ax, (7.6, 3.2), (8.0, 3.2))
    ax.text(5, 1.5, "GET /health - /api/v1/runtime - /runs/{id}/summary|events|paths - /results/comparison - /scenario/*",
            ha="center", fontsize=7, color=SUBTLE)
    _save(fig, FIG_DIR / "fig09_api.png")


def fig_dashboard():
    fig, ax = _fig_header("Fig 10 — Next.js dashboard (dashboard/)",
                          "App Router pages > components (Cytoscape + Recharts) > Zod-validated API client")
    _box(ax, (0.15, 3.4), 2.5, 1.2, "/ + /research\n/runs/[id] + /scenario", title="Pages")
    _box(ax, (3.0, 3.4), 3.6, 1.2, "RunSelector - MetricCards - Charts\nTimeline - NetworkGraph - Replay", title="Components")
    _box(ax, (7.0, 3.4), 2.8, 1.2, "api.ts - contracts.ts\ntime.ts - selection.ts", title="lib/ (Zod)")
    _box(ax, (3.0, 1.8), 3.6, 1.0, "play/pause/speed/filter\nhost + min-score", title="ReplayControls")
    _box(ax, (7.0, 1.8), 2.8, 1.0, "SSE stream\nlimit 2000 (max 5000)", title="FastAPI")
    _arrow(ax, (2.65, 4.0), (3.0, 4.0))
    _arrow(ax, (6.6, 4.0), (7.0, 4.0))
    _arrow(ax, (4.8, 3.4), (4.8, 2.8))
    _arrow(ax, (8.4, 3.4), (8.4, 2.8))
    _save(fig, FIG_DIR / "fig10_dashboard.png")


def fig_authchain():
    fig, ax = _fig_header("Fig 11 — AuthChain held-out-technique benchmark",
                          "6 known techniques train/valid - 4 unseen strictly after validation_end - G1..G4 gates")
    steps = ["Generator\nseed 2026", "Leave-one-out\nsplit", "Train/valid\nknown only",
             "Standardize\ntrain stats", "Fit + valid\nthreshold 50k/M", "Score future\nheld-out", "Event+path\nmetrics"]
    w = 1.25
    y = 2.9
    for i, s in enumerate(steps):
        x = 0.12 + i * (w + 0.14)
        fill = "#E6F4F1" if i in (1, 5) else LIGHT
        _box(ax, (x, y), w, 1.3, s, title=f"S{i+1}", fill=fill, tsize=6.2)
        if i < len(steps) - 1:
            _arrow(ax, (x + w, y + 0.65), (x + w + 0.14, y + 0.65))
    ax.text(5, 1.9, "G1 STAR-TGN recall > TGN with non-overlapping CIs  |  G3 STAR-TGN > no-RPS  |  verdict G1 fail / G2 fail / G3 pass / G4 fail",
            ha="center", fontsize=7.5, style="italic", color=TEAL,
            bbox=dict(facecolor="#E6F4F1", edgecolor=TEAL, boxstyle="round,pad=0.3"))
    _save(fig, FIG_DIR / "fig11_authchain.png")


def fig_deploy():
    fig, ax = _fig_header("Fig 12 — Deployment and operations view",
                          "Windows host - uv venv + npm - 8 verification gates - verified shutdown")
    _box(ax, (0.15, 3.3), 2.3, 1.3, "uv sync --extra dev\ntorch CPU/GPU", title=".venv")
    _box(ax, (0.15, 1.7), 2.3, 1.3, "npm ci\nNext 16 build", title="dashboard/node")
    _box(ax, (2.85, 2.5), 2.3, 1.3, "7 stages\nresume + hashes", title="run_project.ps1")
    _box(ax, (5.5, 2.5), 2.0, 1.3, "pytest+ruff+mypy\nvitest+Playwright", title="verify (8 gates)")
    _box(ax, (7.9, 2.5), 1.9, 1.3, ":8000 + :3000\nPID-tracked", title="start/stop_app")
    for a, b in [((2.45, 3.95), (2.85, 3.15)), ((2.45, 2.35), (2.85, 2.85)),
                 ((5.15, 3.15), (5.5, 3.15)), ((7.5, 3.15), (7.9, 3.15))]:
        _arrow(ax, a, b)
    _save(fig, FIG_DIR / "fig12_deploy.png")


def build_all_figs():
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig_pipeline()
    fig_context()
    fig_container()
    fig_subset()
    fig_invariant()
    fig_tgn()
    fig_startgn()
    fig_protocol()
    fig_api()
    fig_dashboard()
    fig_authchain()
    fig_deploy()
    return sorted(str(p) for p in FIG_DIR.glob("fig*.png"))


# ----------------------------------------------------------------------------
# Markdown -> PDF (reportlab platypus)
# ----------------------------------------------------------------------------

def md_inline(text):
    """Convert inline markdown (**bold**, `code`, links) to reportlab mini-HTML."""
    s = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`([^`]+?)`", r'<font face="Courier" size="8">\1</font>', s)
    s = re.sub(r"\[([^\]]+?)\]\([^)]+?\)", r"\1", s)
    s = re.sub(r"\[([^\]]+?)\]\(#[^)]*\)", r"\1", s)
    return s


def build_pdf():
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import (
        HRFlowable, Image, PageBreak, Paragraph, Spacer, Table, TableStyle,
    )
    from reportlab.platypus import SimpleDocTemplate

    PAGE_W, PAGE_H = A4
    NAVY_C = colors.HexColor(NAVY)
    TEAL_C = colors.HexColor(TEAL)
    LIGHT_C = colors.HexColor(LIGHT)

    styles = getSampleStyleSheet()
    s_title = ParagraphStyle("Title2", parent=styles["Title"], fontSize=26,
                             leading=30, textColor=NAVY_C, alignment=1, spaceAfter=6)
    s_sub = ParagraphStyle("Sub", parent=styles["Normal"], fontSize=11,
                           leading=15, textColor=colors.HexColor("#334155"),
                           alignment=1, spaceAfter=12)
    s_h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=15,
                          leading=19, textColor=NAVY_C, spaceBefore=14, spaceAfter=6,
                          keepWithNext=True, borderPadding=(0, 0, 4, 0))
    s_h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12.5,
                          leading=16, textColor=NAVY_C, spaceBefore=10, spaceAfter=4,
                          keepWithNext=True)
    s_h3 = ParagraphStyle("H3", parent=styles["Heading3"], fontSize=10.5,
                          leading=14, textColor=TEAL_C, spaceBefore=8, spaceAfter=3,
                          keepWithNext=True)
    s_body = ParagraphStyle("Body", parent=styles["Normal"], fontSize=9,
                            leading=13.5, spaceAfter=5, alignment=4)
    s_bullet = ParagraphStyle("Bullet", parent=s_body, leftIndent=16,
                              firstLineIndent=0, bulletIndent=8, spaceAfter=3, alignment=0)
    s_code = ParagraphStyle("Code", parent=styles["Code"], fontName="Courier",
                            fontSize=7.5, leading=10.5, textColor=colors.HexColor("#111827"),
                            backColor=LIGHT_C, borderPadding=(6, 6, 6, 8), spaceAfter=6)
    s_quote = ParagraphStyle("Quote", parent=s_body, leftIndent=14,
                             textColor=colors.HexColor("#475569"), fontName="Helvetica-Oblique",
                             borderPadding=(4, 4, 4, 8), spaceAfter=6)
    s_cap = ParagraphStyle("Cap", parent=styles["Normal"], fontSize=7.5,
                           leading=10, textColor=colors.HexColor("#64748B"),
                           alignment=1, spaceAfter=8)
    s_toc = ParagraphStyle("TOC", parent=styles["Normal"], fontSize=9.5,
                           leading=15, textColor=colors.HexColor("#1F2937"))

    fig_files = build_all_figs()
    fig_map = {}
    for i, fp in enumerate(fig_files, start=1):
        fig_map[i] = fp  # mermaid block order == fig order

    raw = MD_PATH.read_text(encoding="utf-8").splitlines()

    story = []
    today = datetime.date.today().isoformat()

    # ---- Cover ----
    story.append(Spacer(1, 3.2 * cm))
    story.append(Paragraph("Lateral-Movement Detection<br/>with Temporal Graphs", s_title))
    story.append(Spacer(1, 0.3 * cm))
    story.append(HRFlowable(width="22%", thickness=2, color=TEAL_C, spaceAfter=10, hAlign="CENTER"))
    story.append(Paragraph("Architecture &amp; Design Document — Design Review", s_sub))
    story.append(Paragraph("TGN / TGAT / TGNN mixture on LANL + AuthChain &nbsp;·&nbsp; reproducible research prototype", s_sub))
    story.append(Spacer(1, 0.6 * cm))
    ctrl = [
        ["Field", "Detail"],
        ["Source document", "docs/architecture.md"],
        ["Date", today],
        ["Codebase", "latmove-tgn v0.1.0 (Python 3.11, Next.js 16, PyG 2.6)"],
        ["Datasets", "LANL Comprehensive Cyber-Security Events + AuthChain (synthetic)"],
        ["Status", "Issued for design review (1-week milestone)"],
    ]
    t = Table([[Paragraph(f"<b>{c}</b>" if r == 0 else c, s_body) for c in row] for r, row in enumerate(ctrl)],
              colWidths=[4.2 * cm, 11.3 * cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY_C),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (0, -1), LIGHT_C),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(t)
    story.append(Spacer(1, 0.7 * cm))
    story.append(Paragraph(
        "Readers: design reviewers, viva examiners, future contributors. "
        "All claims are grounded in the checked-in code and regenerable artifacts; "
        "section headers cite exact file paths and line anchors.", s_body))
    story.append(PageBreak())

    # ---- Manual TOC ----
    story.append(Paragraph("Contents", s_h1))
    toc_items = [
        "1 &nbsp; System at a glance", "2 &nbsp; High-level architecture (C4 L1/L2)",
        "3 &nbsp; Data &amp; temporal correctness", "4 &nbsp; Technology stack &amp; rationale",
        "5 &nbsp; TGN family — TGN vs TGAT vs TGNN vs STAR-TGN",
        "6 &nbsp; Feature engineering (causal, past-only)", "7 &nbsp; Training",
        "8 &nbsp; Evaluation", "9 &nbsp; Reproducibility",
        "10 &nbsp; API &amp; Dashboard", "11 &nbsp; AuthChain benchmark",
        "12 &nbsp; Deployment &amp; operations", "13 &nbsp; Deferred scope &amp; roadmap",
        "14 &nbsp; Design decisions (ADRs)", "15 &nbsp; References", "16 &nbsp; Appendix",
    ]
    for it in toc_items:
        story.append(Paragraph(it, s_toc))
    story.append(Paragraph(
        "How to use this document at review: start at Fig 1 (pipeline) and Fig 5 (temporal invariant), "
        "then Fig 6 vs Fig 7 (base TGN vs STAR-TGN mixture). Every figure is also a PNG in "
        "docs/architecture_figs/ for slides.", s_quote))

    # ---- Body: parse markdown ----
    mermaid_idx = 0
    i = 0
    in_code = False
    code_lang = ""
    code_buf = []
    table_buf = []

    def flush_table():
        if not table_buf:
            return
        rows = []
        for line in table_buf:
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows.append(cells)
        # drop separator row
        rows = [r for r in rows if not all(set(c) <= set(":- ") for c in r)]
        if not rows:
            table_buf.clear()
            return
        ncols = max(len(r) for r in rows)
        rows = [r + [""] * (ncols - len(r)) for r in rows]
        avail = PAGE_W - 4 * cm
        cw = [avail / ncols] * ncols
        if ncols >= 3:
            cw = [avail * 0.28] + [avail * 0.72 / (ncols - 1)] * (ncols - 1)
        data = [[Paragraph(md_inline(c), s_body) for c in row] for row in rows]
        tt = Table(data, colWidths=cw, repeatRows=1)
        tt.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY_C),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_C]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(Spacer(1, 0.15 * cm))
        story.append(tt)
        story.append(Spacer(1, 0.25 * cm))
        table_buf.clear()

    def flush_code():
        if not code_buf:
            return
        body = "\n".join(code_buf)
        # wrap long lines
        wrapped = []
        for ln in body.split("\n"):
            if len(ln) > 105:
                wrapped.extend(textwrap.wrap(ln, 105, break_long_words=False,
                                             break_on_hyphens=False) or [""])
            else:
                wrapped.append(ln)
        story.append(Paragraph("<br/>".join(
            md_inline("") .join([""]) .join([""])  # noop keep
            if False else re.sub(r"", "", "") for _ in [0]
        ) if False else "<br/>".join(
            __import__("html").escape(ln).replace(" ", "&nbsp;") if ln.strip() else "<br/>"
            for ln in wrapped), s_code))
        code_buf.clear()

    while i < len(raw):
        line = raw[i]
        stripped = line.strip()

        # fenced blocks
        if stripped.startswith("```"):
            if not in_code:
                in_code = True
                code_lang = stripped[3:].strip()
                code_buf = []
                if code_lang == "mermaid":
                    pass
            else:
                in_code = False
                if code_lang == "mermaid":
                    mermaid_idx += 1
                    fp = fig_map.get(mermaid_idx)
                    if fp and pathlib.Path(fp).exists():
                        img = Image(fp, width=PAGE_W - 4 * cm,
                                    height=(PAGE_W - 4 * cm) * 0.56)
                        img.hAlign = "CENTER"
                        story.append(Spacer(1, 0.15 * cm))
                        story.append(img)
                        story.append(Paragraph(
                            f"Rendered diagram {mermaid_idx} of 12 — source Mermaid block "
                            f"preserved in docs/architecture.md; PNG: "
                            f"docs/architecture_figs/{pathlib.Path(fp).name}", s_cap))
                    else:
                        story.append(Paragraph("<br/>".join(
                            __import__("html").escape(ln) for ln in code_buf), s_code))
                    code_buf = []
                else:
                    flush_code()
                code_lang = ""
            i += 1
            continue
        if in_code:
            code_buf.append(line.rstrip())
            i += 1
            continue

        # tables
        if stripped.startswith("|") and stripped.endswith("|"):
            table_buf.append(stripped)
            i += 1
            # flush when next line not table
            if i >= len(raw) or not raw[i].strip().startswith("|"):
                flush_table()
            continue

        if stripped == "---":
            story.append(HRFlowable(width="100%", thickness=0.6,
                                    color=colors.HexColor("#CBD5E1"),
                                    spaceBefore=8, spaceAfter=8))
            i += 1
            continue
        if line.startswith("# "):
            story.append(Paragraph(md_inline(line[2:].strip()), s_title))
            i += 1
            continue
        if line.startswith("## "):
            story.append(Paragraph(md_inline(line[3:].strip()), s_h1))
            i += 1
            continue
        if line.startswith("### "):
            story.append(Paragraph(md_inline(line[4:].strip()), s_h2))
            i += 1
            continue
        if line.startswith("#### "):
            story.append(Paragraph(md_inline(line[5:].strip()), s_h3))
            i += 1
            continue
        if stripped.startswith("&gt;") or stripped.startswith(">"):
            q = stripped[4:] if stripped.startswith("&gt;") else stripped[1:]
            story.append(Paragraph(md_inline(q.strip()), s_quote))
            i += 1
            continue
        m_bul = re.match(r"^(\s*)[-*]\s+(.*)$", line)
        m_num = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
        if m_bul or m_num:
            m = m_bul or m_num
            indent = len(m.group(1))
            txt = m.group(2)
            style = ParagraphStyle(f"bul{indent}", parent=s_bullet,
                                   leftIndent=16 + min(indent, 4) * 8)
            story.append(Paragraph(md_inline(txt), style, bulletText="•"))
            i += 1
            continue
        if not stripped:
            i += 1
            continue
        # regular paragraph (join soft-wrapped lines)
        para_lines = [stripped]
        j = i + 1
        while j < len(raw):
            nxt = raw[j].strip()
            if not nxt or nxt.startswith(("#", "|", "-", "*", ">", "```")) or re.match(r"^\d+\.\s", nxt):
                break
            para_lines.append(nxt)
            j += 1
        story.append(Paragraph(md_inline(" ".join(para_lines)), s_body))
        i = j

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(2 * cm, 1.2 * cm, "latmove-tgn — Architecture & Design (review issue)")
        canvas.drawRightString(PAGE_W - 2 * cm, 1.2 * cm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(PDF_PATH), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=1.8 * cm, bottomMargin=1.8 * cm,
        title="latmove-tgn — Architecture & Design",
        author="latmove-tgn project",
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print(f"Wrote {PDF_PATH} ({PDF_PATH.stat().st_size/1024:.0f} KB)")
    print(f"Figures: {len(fig_files)} in {FIG_DIR}")


if __name__ == "__main__":
    build_pdf()
