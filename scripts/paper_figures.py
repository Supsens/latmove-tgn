"""Paper figures: Kaggle PR operating points, alerts/day, architecture SVG."""

from __future__ import annotations

import csv
import json
import math
import zipfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "artifacts" / "lanl-slice"
FIG = RES / "figures"
METRICS = RES / "metrics1.csv"
SLICE = RES / "slice_meta.json"


def iso_f1(f1: float, rec: np.ndarray) -> np.ndarray:
    rec = np.asarray(rec)
    denom = 2.0 * rec - f1
    out = np.full_like(rec, np.nan, dtype=float)
    ok = denom > 1e-9
    out[ok] = (f1 * rec[ok]) / denom[ok]
    out[(out < 0) | (out > 1)] = np.nan
    return out


def load_kaggle_rows() -> list[dict]:
    with METRICS.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plot_pr_kaggle(rows: list[dict], prevalence: float) -> None:
    FIG.mkdir(parents=True, exist_ok=True)
    colors = {
        "TGN": "#c45c26",
        "XGBoost": "#4a6fa5",
        "IsolationForest": "#6f8f6a",
        "GraphSAGE": "#7a5c45",
    }
    rec_grid = np.linspace(0.02, 0.99, 200)
    fig, ax = plt.subplots(figsize=(6.2, 4.8))
    for f1 in (0.01, 0.02, 0.05):
        p = iso_f1(f1, rec_grid)
        ax.plot(rec_grid, p, color="#d0d0d0", linewidth=0.8)
        ax.text(0.92, float(np.nanmax(p[-20:])) if np.isfinite(np.nanmax(p[-20:])) else 0.02, f"F1={f1}", color="#888", fontsize=7)
    ax.axhline(prevalence, color="#888", linestyle="--", linewidth=0.9, label=f"random AP ≈ {prevalence:.4f}")
    for r in rows:
        name = r["model"]
        rec = float(r["recall"])
        prec = float(r["precision"])
        ap = float(r["pr_auc"])
        ax.scatter(
            rec,
            prec,
            s=70 if name == "TGN" else 48,
            color=colors.get(name, "#333"),
            zorder=5,
            label=f"{name}  AP={ap:.3f}",
        )
        ax.annotate(name, (rec, prec), textcoords="offset points", xytext=(6, 6), fontsize=8)
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(0, 0.04)
    ax.set_title("Kaggle LANL test (212 / 607,088). Points = val F1-max, FPR ≤ 5%.")
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    fig.tight_layout()
    fig.savefig(FIG / "pr_kaggle.png", dpi=200)
    plt.close(fig)


def plot_local_tgn_pr() -> None:
    npz = RES / "tgn_test_scores.npz"
    if not npz.exists():
        return
    z = np.load(npz)
    y, s, split = z["y"], z["risk"], z["split"]
    te = split == 2
    yt, st = y[te], s[te]
    order = np.argsort(-st)
    yo = yt[order]
    tp = np.cumsum(yo == 1)
    fp = np.cumsum(yo == 0)
    rec = tp / max(int((yt == 1).sum()), 1)
    prec = tp / np.maximum(tp + fp, 1)
    fig, ax = plt.subplots(figsize=(6.2, 4.8))
    ax.plot(rec, prec, color="#c45c26", linewidth=1.5, label="TGN (local 9954-node slice)")
    ax.axhline(float((yt == 1).mean()), color="#888", linestyle="--", linewidth=0.9, label="random")
    ax.set_xlabel("Recall")
    ax.set_ylabel("Precision")
    ax.set_title("Appendix only — local slice PR curve (not the Kaggle table)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "pr_local_slice.png", dpi=200)
    plt.close(fig)


def alerts_per_day(rows: list[dict], meta: dict) -> dict:
    t_min, t_max = int(meta["t_min"]), int(meta["t_max"])
    span = t_max - t_min
    # Benign (and thus the stream) uses a 70/15/15 time cut; test ≈ last 15% of the slice clock.
    test_seconds = 0.15 * span
    test_days = test_seconds / 86400.0
    tgn = next(r for r in rows if r["model"] == "TGN")
    fp, tp = int(tgn["fp"]), int(tgn["tp"])
    out = {
        "t_min": t_min,
        "t_max": t_max,
        "assumed_test_fraction_of_clock": 0.15,
        "test_seconds": test_seconds,
        "test_days": test_days,
        "tp": tp,
        "fp": fp,
        "alerts": tp + fp,
        "fp_per_day": fp / test_days,
        "tp_per_day": tp / test_days,
        "alerts_per_day": (tp + fp) / test_days,
        "fpr": float(tgn["fpr"]),
        "note": "Clock fraction 0.15 follows the benign 70/15/15 split. Exact test t-span was not stored in slice_meta.json.",
    }
    return out


def write_architecture_svg() -> None:
    svg = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="980" height="420" viewBox="0 0 980 420">
  <rect width="980" height="420" fill="#faf9f6"/>
  <style>
    .box { fill:#fff; stroke:#353534; stroke-width:1.2; }
    .t { font-family: Segoe UI, Helvetica, sans-serif; fill:#161615; }
    .s { font-size:12px; }
    .h { font-size:13px; font-weight:600; }
    .m { font-size:11px; fill:#555; }
    .arr { stroke:#353534; stroke-width:1.4; fill:none; marker-end:url(#a); }
  </style>
  <defs>
    <marker id="a" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
      <path d="M0,0 L8,3 L0,6 Z" fill="#353534"/>
    </marker>
  </defs>
  <text x="24" y="28" class="t h">Temporal graph IDS — data flow</text>
  <rect x="24" y="52" width="170" height="120" class="box" rx="6"/>
  <text x="36" y="76" class="t h">LANL logs</text>
  <text x="36" y="98" class="t s">auth.txt · flows.txt</text>
  <text x="36" y="116" class="t s">redteam.txt labels</text>
  <text x="36" y="144" class="t m">hosts = nodes</text>
  <text x="36" y="160" class="t m">events = timed edges</text>

  <path class="arr" d="M194 112 H 230"/>
  <rect x="230" y="52" width="180" height="120" class="box" rx="6"/>
  <text x="242" y="76" class="t h">Time-ordered graph</text>
  <text x="242" y="98" class="t s">src, dst, t, features</text>
  <text x="242" y="116" class="t s">train / val / test by time</text>
  <text x="242" y="144" class="t m">no global file dt</text>

  <path class="arr" d="M410 112 H 446"/>
  <rect x="446" y="40" width="210" height="144" class="box" rx="6"/>
  <text x="458" y="64" class="t h">Compact TGN</text>
  <text x="458" y="86" class="t s">node memory (GRU)</text>
  <text x="458" y="104" class="t s">time encoding</text>
  <text x="458" y="122" class="t s">last-neighbor embed</text>
  <text x="458" y="140" class="t s">edge risk score ∈ [0,1]</text>
  <text x="458" y="166" class="t m">vs XGB · IF · GraphSAGE</text>

  <path class="arr" d="M656 112 H 692"/>
  <rect x="692" y="52" width="264" height="120" class="box" rx="6"/>
  <text x="704" y="76" class="t h">Detect</text>
  <text x="704" y="98" class="t s">threshold from val (FPR ≤ 5%)</text>
  <text x="704" y="116" class="t s">time-respecting walk</text>
  <text x="704" y="144" class="t m">foothold → … → current hop</text>

  <rect x="24" y="220" width="932" height="168" class="box" rx="6"/>
  <text x="40" y="248" class="t h">Analyst console</text>
  <text x="40" y="272" class="t s">Replay LANL edges  ·  inject a 5-hop chain  ·  numbered L→R path  ·  alert list with delay</text>
  <rect x="40" y="292" width="200" height="72" rx="4" fill="#161615"/>
  <text x="52" y="322" class="t s" fill="#afaeac">Events</text>
  <text x="52" y="342" class="t s" fill="#faf9f6">C17693 → C…  risk</text>
  <rect x="260" y="292" width="420" height="72" rx="4" fill="#1c1c1b"/>
  <circle cx="300" cy="328" r="10" fill="none" stroke="#c45c26"/>
  <circle cx="400" cy="328" r="10" fill="none" stroke="#c45c26"/>
  <circle cx="500" cy="328" r="10" fill="none" stroke="#c45c26"/>
  <circle cx="600" cy="328" r="10" fill="none" stroke="#c45c26"/>
  <line x1="310" y1="328" x2="390" y2="328" stroke="#c45c26"/>
  <line x1="410" y1="328" x2="490" y2="328" stroke="#c45c26"/>
  <line x1="510" y1="328" x2="590" y2="328" stroke="#c45c26"/>
  <text x="280" y="354" class="t m" fill="#868584">hop 1</text>
  <text x="480" y="354" class="t m" fill="#868584">reconstructed path</text>
  <rect x="700" y="292" width="232" height="72" rx="4" fill="#1c1c1b"/>
  <text x="712" y="322" class="t s" fill="#c45c26">Alert</text>
  <text x="712" y="342" class="t s" fill="#afaeac">delay · hops · why</text>
</svg>
"""
    FIG.mkdir(parents=True, exist_ok=True)
    (FIG / "architecture.svg").write_text(svg, encoding="utf-8")


def copy_kaggle_roc() -> None:
    zpath = RES / "kaggle_artifacts.zip"
    if not zpath.exists():
        return
    FIG.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as zf:
        for name in zf.namelist():
            if name.endswith("roc.png"):
                (FIG / "roc_kaggle.png").write_bytes(zf.read(name))
                break


def main() -> None:
    rows = load_kaggle_rows()
    meta = json.loads(SLICE.read_text(encoding="utf-8"))
    n_test = int(meta["n_test"])
    n_mal_test = int(meta["malicious_test"])
    prevalence = n_mal_test / n_test
    plot_pr_kaggle(rows, prevalence)
    plot_local_tgn_pr()
    copy_kaggle_roc()
    write_architecture_svg()
    alerts = alerts_per_day(rows, meta)
    (RES / "alerts_per_day.json").write_text(json.dumps(alerts, indent=2), encoding="utf-8")
    print("prevalence", prevalence)
    print("alerts", json.dumps(alerts, indent=2))
    print("wrote", FIG)


if __name__ == "__main__":
    main()
