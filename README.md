# latmove-tgn — Temporal Graph IDS for Lateral Movement (LANL)

Detects multi-stage **lateral movement** in enterprise authentication logs. Hosts are nodes, every
authentication or network flow is a time-stamped directed edge, and a compact **Temporal Graph
Network** (TGN) scores each new edge as it arrives. High-risk edges are stitched into a
time-respecting foothold → target path and rendered in an analyst console with a plain-English
explanation.

Trained and evaluated on the **real LANL Comprehensive Multi-Source Cyber-Security Events**
dataset — not a synthetic or class-balanced benchmark.

![Architecture](paper/figures/architecture.png)

## Headline results (v2 — strict protocol)

> **The v1 numbers below this section were measured on a broken split and are retained
> only for the record. Do not quote them.** See [Why v2 numbers are lower](#why-v2-numbers-are-lower).

Slice: **3,242,208 real LANL events, 13,986 hosts, 706 red-team labels**. Split by
`strict_time_splits` — **one wall-clock boundary for every event**, so train/val contain
nothing that happens after a test event. Threshold fitted on validation only.

Test split: **972,660 events, 75 red-team positives, base rate 0.0077%**.

| Metric | TGN v2 | Random ranker |
| --- | --- | --- |
| PR-AUC (AP) | **0.00486** | 0.0000771 |
| Lift over random | **63×** | 1× |
| ROC-AUC | 0.926 | 0.500 |
| Precision | 0.0062 | — |
| Recall | 0.307 (23 / 75) | — |
| FPR | 0.38% (3,705 FP) | — |

Real-time engine: **625 events/s**, p50 latency **1.54 ms**, p99 **2.20 ms**, single CPU thread.

Source of truth: [`results/metrics_v2.csv`](results/metrics_v2.csv),
[`results/paper_numbers_v2.md`](results/paper_numbers_v2.md),
[`results/realtime_bench.json`](results/realtime_bench.json).

### Why v2 numbers are lower

v1 reported PR-AUC 0.0284, but on a **label-aware split that is not a valid temporal
protocol**: positives were cut at 50/70% of the *label* sequence while negatives were cut at
70/85% of the *event* sequence. Those boundaries fall at different wall-clock times, so

* 165 of that split's 212 test positives occur before **every** test negative — the test set
  is not a time slice at all, and
* the training set contains benign traffic recorded *after* the attacks being scored.

[`results/split_leak_ablation.md`](results/split_leak_ablation.md) retrains the identical
model on both splits (same seed, same hyperparameters). The honest reading is narrower than
"the leak inflated everything":

| | test events | positives | base rate | PR-AUC | lift vs random | positives before first test negative |
| --- | --- | --- | --- | --- | --- | --- |
| strict | 972,660 | 75 | 0.0077% | 0.00706 | **92×** | 0 |
| legacy | 486,438 | 212 | 0.0436% | 0.02979 | 68× | 165 |

Raw AP is 4.2× higher on the legacy split — but its base rate is also 5.7× higher, and PR-AUC
scales with base rate. Normalised as lift over random the strict split is *better* (92× vs
68×). So: the legacy number is **not comparable to anything**, v1's 0.0284 and v2's 0.00486
must never share a table, and ranking quality per unit of base rate did **not** degrade under
the honest protocol. The strict cut costs 631 of 706 labels because LANL's campaign is
front-loaded — an unavoidable tax, since a strict cut cannot invent future attacks.

Baselines have not yet been re-run under the strict split, so **no v2 model comparison table
exists**. That is the top item in *Future work*; the v1 baseline table below is not a
substitute.

---

## v1 results (legacy split — retained for the record, not for quoting)

Test split: **607,088 events, 212 red-team positives, base rate 0.035%**, legacy label-aware
split (invalid, see above), threshold fitted on validation only.

| Model | PR-AUC (AP) | ROC-AUC | Precision | Recall | FPR | First-alert delay |
| --- | --- | --- | --- | --- | --- | --- |
| Random ranker | 0.00035 | 0.500 | — | — | — | — |
| Isolation Forest | 0.00026 | 0.388 | 0.000 | 0.000 | 1.86% | 745,301 s |
| XGBoost (per-connection) | 0.00134 | 0.820 | 0.0028 | 0.009 | 0.12% | 72,485 s |
| GraphSAGE (static graph) | 0.00178 | **0.877** | 0.0019 | 0.057 | 1.03% | 451 s |
| TGN | 0.02839 | 0.832 | 0.0134 | 0.373 | 0.96% | 494 s |

Source: [`results/metrics1.csv`](results/metrics1.csv) and
[`results/paper_numbers1.md`](results/paper_numbers1.md). The *relative* ordering of models
here is still informative (all four shared the same flawed split); the absolute AP values are
not.

### Read PR-AUC, not ROC-AUC or F1

With 972,585 negatives against 75 positives, ROC-AUC and accuracy are close to meaningless: a
detector can score 99.9% accuracy while catching nothing. v2 makes the trap concrete — **ROC-AUC
rises from 0.832 (v1) to 0.926 (v2) while PR-AUC falls**, because separating red-team events from
the *easy* majority of benign traffic is enough to bend an ROC curve. Judge on PR-AUC and lift.

<p align="center">
  <img src="paper/figures/pr_kaggle.png" width="46%" alt="Precision-recall curves (v1 split)">
  <img src="paper/figures/roc_kaggle.png" width="46%" alt="ROC curves (v1 split)">
</p>

*(Curves above are from the v1 legacy split and have not been regenerated for v2.)*

For external context, Euler (NDSS'22) reports AP 0.04–0.05 on LANL and Argus (IEEE S&P'24) reports
AP 0.32; Jbeil's 0.997 AUC measures a *different task* (inductive link/path prediction with threat
augmentation) and is not comparable. Those papers also use their own slices and splits, so even the
v2 strict number is not a like-for-like comparison. **This is a compact prototype, not a
state-of-the-art claim.** See [`docs/literature_review.md`](docs/literature_review.md).

At the calibrated threshold v2 finds 23 of 75 red-team events with 3,705 false positives over a
14.5-day test window, which is **≈255 alerts/day** — better ranking than v1, still an undeployable
operating point. Fixing that (a fixed daily alert budget instead of F1-maximisation) is the top
item in *Future work*.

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
   every event touching a red-team host, subsample benign traffic with a deterministic hash stride.
   v2 result: **3.24 M events, 13,986 hosts, 706 labels over ~30 days**
   ([`scripts/stream_lanl.sh`](scripts/stream_lanl.sh) reproduces it byte-identically).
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
src/data/preprocess.py     streaming LANL slicer; strict_time_splits (v2) + legacy time_splits
src/detect/score.py        threshold calibration (max-F1 under an FPR cap)
src/detect/paths.py        time-respecting path reconstruction
src/detect/explain.py      natural-language alert summary
src/attack_sim/lateral.py  synthetic 5-hop pass-the-hash injection
train/                     train_tgn.py, train_tgn_v2.py, train_baselines.py, eval_all.py
scripts/stream_lanl.sh     v2: reproduce the slice inputs from the real dumps
scripts/build_slice_v2.py  v2: pack the sampled lines into lanl_slice.npz
scripts/split_ablation.py  v2: strict-vs-legacy split leak ablation
scripts/bench_realtime.py  v2: single-event latency / throughput benchmark
notebooks/kaggle_run.py    the single script that produced the v1 numbers
app/server.py              v1 FastAPI backend for the analyst console
app/server_v2.py           v2 real-time backend: WebSocket replay + red-team drill
app/static_v2/             v2 console frontend (no build step)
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

**v2 (recommended — strict split, real dump, ~50 min on 2 CPU cores):**

```bash
bash scripts/stream_lanl.sh          # stream + sample the real dumps -> lanl_slice.npz
python3 train/train_tgn_v2.py --epochs 4   # -> checkpoints/tgn_v2.pt, results/metrics_v2.csv
python3 scripts/bench_realtime.py    # -> results/realtime_bench.json
python3 scripts/split_ablation.py    # -> results/split_leak_ablation.md
```

v1 local pipeline (small slice, legacy split — kept for reproducibility only):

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

**v2 real-time console** (single process, no build step, serves its own frontend):

```bash
python3 -m uvicorn app.server_v2:app --host 127.0.0.1 --port 8000
# open http://127.0.0.1:8000
```

It replays the chronological **test** split through the trained TGN over a WebSocket at a
configurable rate (1–120 ev/s), scoring one edge at a time — 625 ev/s capacity, p99 latency
2.2 ms, so the rate limit is presentation, not compute. The v2 checkpoint carries *warm* node
memory captured at the test boundary, so there is no warm-up pass.

"Red-team drill" injects a synthetic 5-hop pass-the-hash chain onto real hosts to exercise path
reconstruction. Injected events are counted in a **separate** `drill_events` / `drill_flagged`
pair and never touch `redteam_flagged`, `benign_flagged` or `mean_risk` — the stat bar shows the
drill counter greyed out and labelled *excluded*. A richer multi-hop chain is held on screen for
25 s so a later single-edge alert cannot wipe it; every alert still lands in the history list.

v1 console (separate Next.js frontend):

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

**Only 75 test positives** under the strict split, so v2 recall has a very wide interval — one
detection moves it by 1.3 points; treat 0.307 as ±10 points. Single seed, no confidence intervals.
**Baselines have not been re-run under the strict split**, so v2 has no model comparison table at
all; the v1 baseline ordering is suggestive but its absolute APs are invalid.

One red-team campaign, and ~95% of its labels involve a single foothold host, so the model may have
learned one attacker's tempo. A 3.24 M-event slice with deliberately reshaped benign density, not
the full 1.65 B-event dump — so the reported base rate is a property of the slice, not of LANL.
Last-neighbour shortcut instead of TGN's temporal neighbour sampler, 4 epochs. Authentication
edges fill only 2 of 6 feature slots, because the LANL auth schema carries no bytes/duration/port.
Every event absent from `redteam.txt` is assumed benign, so precision is a lower bound. The
path-reconstruction figures come from *injected* chains, not LANL labels. Full list:
[`docs/limitations.md`](docs/limitations.md).

## Future work, ranked by payoff

**Re-run all baselines under `strict_time_splits`** so v2 has a real comparison table (nothing
else in this list matters until the comparison is honest) → enrich the authentication features
(logon type, auth type, orientation, recent failure counts, time-of-day are all in the raw records
and unused) → calibrate to a fixed daily alert budget or FPR ≤ 0.05% instead of maximising F1 →
train an AP-shaped ranking loss instead of weighted BCE → five seeds with confidence intervals
(75 test positives makes this mandatory, not optional) → restore the *k*-neighbour temporal
sampler and report the ablation → sparse adjacency for the GraphSAGE baseline (it currently
materialises a dense n×n matrix) → a second dataset (OpTC) or a TGAT variant on the identical
slice.

## References

Kent, *Comprehensive, Multi-Source Cyber-Security Events*, LANL 2015 (doi:10.17021/1179829) ·
Rossi et al., *Temporal Graph Networks*, ICML GRL 2020 · Xu et al., *TGAT*, ICLR 2020 ·
King & Huang, *Euler*, NDSS 2022 · Ho et al., *Hopper*, USENIX Security 2021 ·
Khoury et al., *Jbeil*, IEEE S&P 2024 · Xu, Shu & Li, *Argus*, IEEE S&P 2024 ·
Hamilton et al., *GraphSAGE*, NeurIPS 2017. Full annotated set with links:
[`docs/literature_review.md`](docs/literature_review.md).

