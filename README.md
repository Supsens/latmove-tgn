# latmove-tgn — Temporal Graph IDS for Lateral Movement (LANL)

Detects multi-stage **lateral movement** in enterprise authentication logs. Hosts are nodes, every
authentication or network flow is a time-stamped directed edge, and a compact **Temporal Graph
Network** (TGN) scores each new edge as it arrives. High-risk edges are stitched into a
time-respecting foothold → target path and rendered in an analyst console with a plain-English
explanation.

Trained and evaluated on the **real LANL Comprehensive Multi-Source Cyber-Security Events**
dataset — not a synthetic or class-balanced benchmark.

![Architecture](paper/figures/architecture.png)

## Headline results

Test split: **607,088 events, 212 red-team positives, base rate 0.035%**. Chronological splits,
threshold fitted on validation only.

| Model | PR-AUC (AP) | ROC-AUC | Precision | Recall | FPR | First-alert delay |
| --- | --- | --- | --- | --- | --- | --- |
| Random ranker | 0.00035 | 0.500 | — | — | — | — |
| Isolation Forest | 0.00026 | 0.388 | 0.000 | 0.000 | 1.86% | 745,301 s |
| XGBoost (per-connection) | 0.00134 | 0.820 | 0.0028 | 0.009 | 0.12% | 72,485 s |
| GraphSAGE (static graph) | 0.00178 | **0.877** | 0.0019 | 0.057 | 1.03% | 451 s |
| **TGN (this repo)** | **0.02839** | 0.832 | **0.0134** | **0.373** | 0.96% | 494 s |

Source of truth: [`results/metrics1.csv`](results/metrics1.csv) and
[`results/paper_numbers1.md`](results/paper_numbers1.md).

### Read PR-AUC, not ROC-AUC or F1

With 606,876 negatives against 212 positives, ROC-AUC and accuracy are close to meaningless: a
detector can score 99.9% accuracy while catching nothing. This repo demonstrates the trap rather
than hiding it — **GraphSAGE has the best ROC-AUC (0.877) and the second-worst ranking quality
(PR-AUC 0.0018)**, because separating red-team events from the *easy* majority of benign traffic is
enough to bend an ROC curve.

<p align="center">
  <img src="paper/figures/pr_kaggle.png" width="46%" alt="Precision-recall curves">
  <img src="paper/figures/roc_kaggle.png" width="46%" alt="ROC curves">
</p>

PR-AUC 0.028 against a 0.00035 base rate is roughly **81× a random ranker**, 16× static GraphSAGE
and 21× XGBoost. For external context, Euler (NDSS'22) reports AP 0.04–0.05 on LANL and Argus
(IEEE S&P'24) reports AP 0.32; Jbeil's 0.997 AUC measures a *different task* (inductive link/path
prediction with threat augmentation) and is not comparable. **This is a compact prototype, not a
state-of-the-art claim.** See [`docs/literature_review.md`](docs/literature_review.md).

At the calibrated threshold the TGN finds 79 of 212 red-team events with 5,820 false positives,
which is ≈1,340 alerts/day — good ranking, undeployable operating point. Fixing that (a fixed daily
alert budget instead of F1-maximisation) is the top item in *Future work*.

### Second experiment: path reconstruction

LANL's labels are mostly isolated authentications on one foothold host (C17693), so path quality is
measured separately on injected 5-hop pass-the-hash chains mixed with decoy edges:

| Metric | Value |
| --- | --- |
| Mean hop recall | **0.950** |
| Complete ordered chain recovered | **0.900** |
| Mean risk, injected hops vs decoys | 0.441 vs 0.030 |

These are **not** LANL red-team detection numbers and must not be quoted as such
([`results/inject_path_success.md`](results/inject_path_success.md)).

## How it works

1. **Slice.** Stream `auth.txt.gz` (7.6 GB) and `flows.txt.gz` without decompressing to disk. Keep
   every event touching a red-team host, subsample benign traffic with a deterministic hash stride
   plus a reservoir gate. Result: 4.05 M events, 14,007 hosts, 706 labels over ~30 days.
2. **Encode.** Per-host GRU **memory**, harmonic (Bochner-style) **time encoding** of the idle gap,
   and a **last-neighbour** summary — about 66.5 k learnable parameters.
3. **Score.** Two heads: an edge-realism head trained as a link predictor (unsupervised surprise)
   and a maliciousness head trained on red-team labels. Fused as
   `risk = 0.45·(1 − σ(realism)) + 0.55·σ(malicious)`.
4. **Reconstruct.** On an alert, walk backward and forward over recent high-risk edges under a
   strict time-monotonicity constraint to recover an ordered hop chain (≤6 hops).
5. **Explain.** Generate a one-paragraph summary naming the foothold, hops, protocol mix and delay.

Memory is updated *after* scoring and outside the autograd graph, so no event is ever scored using
its own effect on memory.

## Repository layout

```
src/models/tgn.py          compact TGN: memory + time encoding + last-neighbour + dual heads
src/models/baselines.py    XGBoost, Isolation Forest, static GraphSAGE
src/data/preprocess.py     streaming LANL slicer, chronological splits
src/detect/score.py        threshold calibration (max-F1 under an FPR cap)
src/detect/paths.py        time-respecting path reconstruction
src/detect/explain.py      natural-language alert summary
src/attack_sim/lateral.py  synthetic 5-hop pass-the-hash injection
train/                     train_tgn.py, train_baselines.py, eval_all.py, overfit_toy.py
notebooks/kaggle_run.py    the single script that produced the reported numbers
app/server.py              FastAPI backend for the analyst console
web/                       Next.js frontend (left-to-right hop diagram)
paper/                     IEEE-style paper (LaTeX sources + compiled PDF)
docs/                      literature review (12 papers), limitations, study plan
results/                   metrics, curves, run logs
```

## Setup

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Data

The LANL dataset is not redistributed here. Download from
<https://csr.lanl.gov/data/cyber1/> and place in `data/raw/`:

```
data/raw/auth.txt.gz
data/raw/flows.txt.gz
data/raw/redteam.txt.gz
```

These files are git-ignored and must never be committed.

## Reproduce

Local pipeline (small slice, CPU-friendly):

```bat
python src/data/preprocess.py --max-time 2600000 --max-events 400000
python train/train_tgn.py --epochs 3
python train/train_baselines.py
python train/eval_all.py
python scripts/eval_inject_path.py
```

The full run behind the reported table is [`notebooks/kaggle_run.py`](notebooks/kaggle_run.py)
(4 epochs, batch 256, memory 64, Adam 1e-3) — one Kaggle GPU session end to end. It writes the
`*1` result files.

> **Gotcha:** two result naming schemes coexist. `metrics1.csv` / `paper_numbers1.md` are the
> corrected ones. The un-suffixed local baseline numbers came from a feature table that leaked a
> global inter-arrival time (`np.diff(t)` over the whole file encodes position, therefore the label)
> and are invalid. The fix was a per-host idle time, `log1p(t − last_seen(host))`.

## Analyst console

```bat
python -m uvicorn app.server:app --reload      # backend on :8000
cd web && npm install && npm run dev           # frontend on :3000
```

![Console](paper/figures/ui_console.png)

The path is drawn as a **left-to-right, time-ordered hop diagram** — deliberately not a
force-directed layout, because a hairball hides the one thing the analyst needs (hop order) and
re-running a physics layout every replay tick makes the picture move for reasons unrelated to the
data. Design rules are in [`DESIGN.md`](DESIGN.md).

> **Security note:** the API has **no authentication** and its inject endpoint mutates live state.
> It is bound to localhost for single-user research use. Add auth before exposing it anywhere.

## Paper

[`paper/tgn_lateral_movement_paper.pdf`](paper/tgn_lateral_movement_paper.pdf) — 10-page
IEEE-conference-style write-up: threat model, method, rare-event evaluation protocol, results,
operating-point analysis, limitations and future work. LaTeX sources sit beside it; `main.tex`
emulates the IEEE layout and carries a comment explaining how to switch to `IEEEtran.cls`.

```bat
cd paper && pdflatex main.tex && pdflatex main.tex
```

## Limitations

One red-team campaign, and ~95% of its labels involve a single foothold host, so the model may have
learned one attacker's tempo. A 4.05 M-event slice with deliberately reshaped benign density, not
the full 1.65 B-event dump. Last-neighbour shortcut instead of TGN's temporal neighbour sampler,
4 epochs, single seed and no confidence intervals (±6 points on recall at n=212). Authentication
edges fill only 2 of 6 feature slots, because the LANL auth schema carries no bytes/duration/port.
Every event absent from `redteam.txt` is assumed benign, so precision is a lower bound. Full list:
[`docs/limitations.md`](docs/limitations.md).

## Future work, ranked by payoff

Enrich the authentication features (logon type, auth type, orientation, recent failure counts,
time-of-day are all in the raw records and unused) → calibrate to a fixed daily alert budget or
FPR ≤ 0.05% instead of maximising F1 → train an AP-shaped ranking loss instead of weighted BCE →
restore the *k*-neighbour temporal sampler and report the ablation → five seeds with confidence
intervals → sparse adjacency for the GraphSAGE baseline (it currently materialises a dense n×n
matrix) → a second dataset (OpTC) or a TGAT variant on the identical slice.

## References

Kent, *Comprehensive, Multi-Source Cyber-Security Events*, LANL 2015 (doi:10.17021/1179829) ·
Rossi et al., *Temporal Graph Networks*, ICML GRL 2020 · Xu et al., *TGAT*, ICLR 2020 ·
King & Huang, *Euler*, NDSS 2022 · Ho et al., *Hopper*, USENIX Security 2021 ·
Khoury et al., *Jbeil*, IEEE S&P 2024 · Xu, Shu & Li, *Argus*, IEEE S&P 2024 ·
Hamilton et al., *GraphSAGE*, NeurIPS 2017. Full annotated set with links:
[`docs/literature_review.md`](docs/literature_review.md).

