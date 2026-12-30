# Demo — fake SOC triage screen (2 minutes in the design review)

## What it is

`index.html` is a **static mock**: a plausible analyst screen filled with **real
numbers** from the v3 AWS matrix (72 runs, all `exit=0`). Open it by
double-clicking — no server, no internet needed. `data.json` holds the same
numbers in machine-readable form.

## Presenter script (say this, ~2 min)

1. Open the page. Point at the honesty banner first: *"This UI is a mock; every
   number on it is from our real 72-run matrix."*
2. Leaderboard: *"GRU 0.153 and TGN 0.150 — a dead heat on the mean. The story
   is the confidence interval: GRU's is tight, TGN's spans 0.01 to 0.36."*
3. Click the three budget buttons: *"Budgets move the operating point — how many
   alerts the SOC triages — but never the ranking, because average precision
   doesn't depend on any threshold. That's why AP is our primary metric."*
4. Seed panel: *"One seed hits 0.36, another 0.01. The collapse is fixed on all
   three; the variance is exactly what Phase 1's attention is designed to kill."*
5. Attack path: *"Illustrative shape, anonymised hosts. Path ranking itself is
   out of scope — we cut Phase 3 deliberately."*

## If they ask "is it live?"

No — and don't pretend otherwise. The honest sentence is: *"Live scoring runs
headless via `scripts/run_experiments.py`; this page is a presentation mock so
the review sees the numbers the way an analyst would."*
