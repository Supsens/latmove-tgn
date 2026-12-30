# Getting started (plain language)

This project looks at **computer logins over time** and tries to spot unusual
ones that might be an attacker moving from machine to machine. It is a
research prototype, not a live security product.

You do **not** need to understand graph neural networks to run it.

## Why LANL F1 looks terrible (this is expected)

The paper numbers are **not** a broken app. They come from a hard, sparse
benchmark:

- LANL `auth.txt` has hundreds of millions of logins. This project scores a
  **research subset**: 25,000 train, 100,000 validation, and 100,000 test
  events (`configs/paper.yaml`), plus every matched red-team login in that
  horizon. That is still not all 58 days.
- Alerts are capped at 10, 100, or 1,000 per million validation events. That
  is a tiny budget on a sea of unlabelled logins.
- **F1 and precision use that frozen budget.** If the few alerts you are
  allowed to raise do not hit those 700 labelled attacks, F1 is 0 and
  precision can be ~0.01. Average precision (ranking quality) is the honest
  LANL metric, and even that stays modest (~0.20 for the best variant).

The live jury prototype is different: you press **Launch lateral attack** and
the detector scores a planted 3-hop path on a small corporate graph. Those
demo F1/precision numbers can look excellent because the attack uses **new
host pairs**. Do not mix them up with the LANL table.

## What you will see

1. Several models score each login.
2. A threshold turns high scores into **alerts**.
3. The dashboard compares models and replays those alerts on a host graph.

The main ranking number is **average precision (AP)**. It asks: “if we rank
logins from most suspicious to least, how well do the published attack logins
rise to the top?”

**F1 can be 0 and still be correct.** F1 only looks at logins that crossed the
alert budget. If the budget is very tight (for example 10 alerts per million)
and none of those alerts were published red-team events, F1 is exactly 0.
Average precision can still be 0.18, 0.13, and so on. The dashboard now shows
AP, precision, recall, and true/false/missed counts so a zero F1 is not
mistaken for “the app is empty”.

## Real paper results (LANL)

The jury demo is not the paper. For the dissertation/paper:

```powershell
.\run_project.ps1 -ForcePreprocess -SkipDownload
```

That rebuilds the subset from the official `auth.txt.gz` (about 7.6 GB) using
`configs/paper.yaml`: 25,000 train, 100,000 validation, 100,000 test events,
10 neural epochs, three seeds, CUDA if available. Expect **overnight** on a
laptop GPU (on the order of 8–16 hours). When it finishes, copy tables from
`results/tables/paper_comparison.tex` and follow `docs/results-guide.md`.

F1 may still be small. Report AP first, disclose the subset, and keep all
seeds.

## Start the dashboard

From the project folder in PowerShell:

```powershell
.\start_app.ps1 -OpenBrowser
```

Then open:

- Live attack demo: http://127.0.0.1:3000
- LANL research lab: http://127.0.0.1:3000/research
- API docs: http://127.0.0.1:8000/docs

On the demo page, wait for normal logins, then click **Launch lateral attack**.
The detector should flag WS-07 → JUMP-01 → DC-01 → FILES-01.

The research lab reads **saved experiment files**. The live stream there plays
those saved LANL logins in time order. Neither view taps your real network.

## Train models on your GPU

`configs/paper.yaml` now uses `device: auto`. If PyTorch can see a CUDA GPU,
TGN, GRU, and GraphSAGE train on it. If not, they stay on CPU.

Check the device:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')"
```

The dashboard header also shows **CPU** or the GPU name from `/api/v1/runtime`.

This repo's default `uv sync` often installs **CPU-only PyTorch**. If
`nvidia-smi` shows a GPU but `torch.cuda.is_available()` is false, install a
CUDA wheel:

```powershell
uv pip install torch --index-url https://download.pytorch.org/whl/cu128
```

Confirm with:

```powershell
.\.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')"
```

Force CPU (useful for tests and matching old paper artifacts):

```yaml
experiment:
  device: cpu
```

Force GPU (fails if none is present):

```yaml
experiment:
  device: cuda
```

Run training:

```powershell
.\run_project.ps1
```

That command downloads data if needed, trains the configured models, and
rebuilds `results/`. GPU training changes wall-clock time and can change
scores slightly versus CPU, so treat a GPU rerun as a new experiment, not a
bit-for-bit copy of the old paper snapshot.

## How to read the dashboard

| Area | Meaning |
|---|---|
| Average precision | How well the model ranks attacks. Higher is better. |
| F1 | Quality of the frozen alert threshold. Can be 0 at tight budgets. |
| True / false / missed | TP / FP / FN after that threshold. |
| Live strip | Counts for events that have arrived in the current stream. |
| Live on | Pulls a real-time event stream from the API and updates the graph as events arrive. |
| Live off + Play | Manual replay through the same saved events. |

Pick a run with budget **1000 / 1M** if you want to see more alerts. Budget
**10 / 1M** is supposed to be sparse.

## If something looks wrong

- Metrics all 0.0% in an old screenshot: that was F1 rounded to one decimal
  percent. Open the updated dashboard; AP is shown as `0.1822`, not `0.0%`.
- Empty graph: turn **Live off** or clear the host filter.
- “Research API unavailable”: start `.\start_app.ps1` first.
- GPU still unused: confirm `torch.cuda.is_available()` is true, then rerun
  `.\run_project.ps1` so new artifacts record `execution_device: cuda`.

More detail lives in `README.md` (research summary) and `README2.md` (folder map).
