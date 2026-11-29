# Design Review — latmove-tgn (Lateral-Movement Detection with Temporal Graphs)

> **How to use this file.** Read top to bottom once (30 min). Rehearse §3 out loud
> twice. Drill §5 Q&A until every answer is one breath. Do §6 one hour a day.
> Open `../demo/index.html` in a browser during §3.6.

---

## 1. Status addendum (read this first — `architecture.md` predates it)

`docs/architecture.md` + `docs/architecture.pdf` describe the system design and are
still accurate, **except** for the work completed after they were written:

| # | Change | Where it lives |
|---|---|---|
| 1 | Train-only z-score standardisation (`train-zscore-v1`) wired into every LANL run; recorded in each run manifest (`feature_scaling`, `feature_mean`, `feature_std`) | `src/latmove_tgn/features/scaling.py`, `src/latmove_tgn/evaluation/evaluator.py` |
| 2 | Per-model hyper-parameter files revived (`configs/models/*.yaml`) with strict key checking; run identity now includes hyper-parameters | `src/latmove_tgn/models/hyperparams.py`, `src/latmove_tgn/models/registry.py` |
| 3 | TGN/STAR-TGN accept `negative_count` (multi-negative training, Phase 2 groundwork) | `src/latmove_tgn/models/tgn.py`, `src/latmove_tgn/models/star_tgn.py` |
| 4 | Full v3 LANL matrix executed on AWS (8 configs × 3 seeds × 3 budgets = 72 runs, all `exit=0`) | `s3://mlcha-2026-908768512420/latmove/matrix/`, §2 below |
| 5 | Gate G0 pre-registered **before** any result was inspected, then evaluated | `docs/experiment-protocol.md` ("Pre-registered Phase 0 gate"), §2 below |
| 6 | Locked forward plan: Option B (SOTA push) + conference-paper target, Phase 3 cut | `docs/architecture.md` §13 |

### v3 matrix headline numbers (mean test AP, 3 seeds, identical for all budgets — AP is threshold-independent)

| Model | Mean AP | 95% CI | v2 reference |
|---|---|---|---|
| gru | 0.153 | [0.108, 0.197] | 0.107 |
| **tgn** | **0.150** | [0.013, 0.364] | 0.091 (collapsed: 1 constant score) |
| tgn_no_edge_features | 0.107 | [0.091, 0.121] | 0.199 |
| tgn_no_memory | 0.048 | [0.035, 0.061] | — |
| tgn_no_time / graphsage / isolation_forest | 0.030–0.032 | tight | — |
| rarity | 0.018 | [0.018, 0.018] | — |

Per-seed TGN APs: **0.013 / 0.072 / 0.364** (seeds 42/43/44). Every seed emits
60k–90k unique validation scores out of 100k — the dead-ReLU collapse is gone on
all seeds, but TGN is seed-unstable. That instability is the declared target of
Phase 1 (attention), not a surprise to hide.

---

## 2. Architecture diagram

![System architecture](design-review-diagram.png)

![Technology stack](design-review-techstack.png)

```mermaid
flowchart LR
    A[LANL auth + red-team labels<br/>raw events] --> B[Subset + splits<br/>train | valid | test]
    B --> C[Causal features +<br/>train-only scaling<br/>past-only, v3]
    C --> D[Scorers<br/>TGN GRU SAGE IF rarity<br/>8 configs x 3 seeds]
    D --> E[Threshold<br/>at alert budget<br/>10/100/1000 per M]
    E --> F[Paths + metrics<br/>AP, P/R, gates G0-G5]
    G[Guardrails: score-before-observe,<br/>frozen run IDs, train-only stats] -.-> C
    G -.-> D
    H[Phases: P0 DONE, P1 tgn_attn,<br/>P2 star_tgn_v2, P4c hardening] -.-> D
```

Data flows left to right exactly once — there is no arrow from the right side
back to the left, and that absence is the entire leakage story (§4, Q&A #4).

---

## 3. Talk track (15 minutes — rehearse with a timer)

### 3.1 Problem, 2 min — say this

> "In an enterprise network, users log in to machines thousands of times a day.
> When an attacker breaks in, they move laterally — one stolen login at a time —
> hiding a handful of malicious authentications inside billions of benign ones.
> Static rules drown analysts in false alerts. Our goal: **rank every
> authentication by suspiciousness so that a fixed alert budget — say 100 alerts
> per million events — catches as much of the real attack as possible.**"

### 3.2 Why temporal graphs, 2 min — say this

> "An authentication log is a graph that changes over time: computers are nodes,
> logins are timestamped edges. A plain sequence model (our GRU baseline) sees
> order but not structure — it cannot ask *who else* a machine talked to. A
> static graph model (GraphSAGE) sees structure but not time. A Temporal Graph
> Network keeps a **memory vector per host**, updated as events stream in, and
> scores each new login from memory + recency + recent neighbours. That is the
> structural bet of this project."

### 3.3 System walk, 4 min — point at the diagram

Walk the six boxes left to right, one sentence each. Then spend the remaining
time on the two things reviewers actually grade:

1. **Causal features** — every feature is computed from past events only
   (pair frequency, fan-out, recency). Combined with train-only standardisation,
   the model can never peek at the future.
2. **Leakage-safe protocol** — chronological splits, score-before-observe
   (an event is scored before it may update memory), validation-only threshold
   selection, frozen run identities so no result is ever overwritten.

### 3.4 Evidence, 3 min — tell the debugging story, not a victory story

> "Our first matrix showed TGN ranking at chance with exactly one unique score —
> raw causal counts above 100 had driven the edge encoder's ReLU dead. We added
> train-only z-scoring and re-ran all 72 runs on AWS. The collapse is gone on
> every seed and mean AP rose from 0.091 to 0.150, at GRU's level. But the fix
> exposed the real problem: per-seed APs of 0.01, 0.07, 0.36. TGN with
> mean-pooling over neighbours is a lottery ticket. Phase 1 replaces mean-pool
> with multi-head attention to stabilise it — and the gate for that phase
> demands both a higher mean *and* lower seed variance."

### 3.5 Plan and risks, 2 min

- Phase 1: `tgn_attn` (attention only — one variable), gate G1′.
- Phase 2: `star_tgn_v2` (hard negatives, technique-invariance, risk gate),
  one gate per mechanism.
- Phase 4c: more seeds, stronger statistics, paper tables.
- Explicitly cut: learned path ranker (Phase 3) — out of conference scope.
- Top risks and mitigations: seed instability (targeted by Phase 1, measured by
  Phase 4c), compute (AWS spot/on-demand fleet, ~$1–3 per matrix), single-intrusion
  labels in LANL (reported as a limitation, AuthChain scenario benchmark as the
  second validity leg).

### 3.6 Demo, 2 min

Open `../demo/index.html`. It is a **mock** SOC triage screen (fake UI, real v3
numbers): model leaderboard, alert-budget switcher (10/100/1000), one example
attack path. Say so out loud — reviewers respect an honest mock over a fake
"live system". Script: "budgets change the operating point, not the ranking —
AP is threshold-independent, which is why it's our primary metric."

---

## 4. Scope, non-goals, risks

**In scope:** LANL detection matrix (Phases 0–2), AuthChain scenario benchmark,
reproducibility machinery, conference paper.
**Non-goals:** real-time deployment, learned path ranking (Phase 3, cut),
multi-dataset generalisation claims, the dashboard as a product (mock only).
**Risks:**

| Risk | Likelihood | Mitigation |
|---|---|---|
| TGN seed instability persists through attention | medium | G1′ has a variance clause; fallback is the GRU-centred negative result, still publishable |
| A mechanism gate fails (Phase 2) | medium | Per-mechanism gates; failures stay out of the final model by design |
| Compute/laptop failure | low now | All matrices run on AWS; laptop is a terminal |
| LANL labels cover one simulated intrusion | certain | Stated as a limitation; AuthChain gives the second validity leg |

---

## 5. Q&A — the 15 questions that actually get asked

1. **"GRU beats TGN — why not just use GRU?"**
   It does on mean AP today (0.153 vs 0.150). The thesis bet is structural: GRU
   cannot do neighbour-aware scoring or path attribution. Attention is the test
   of whether structure pays; if G1′ fails, GRU wins and that is a publishable
   negative result, not a project failure.
2. **"Your best model is `tgn_no_edge_features` at 0.199 in v2 — why did v3 drop it to 0.107?"**
   v2's 0.199 was the *symptom*: with no edge encoder there was nothing for the
   dead ReLU to kill, so it looked best for the wrong reason. Standardisation
   fixed the real model; the ablation ranking changed because the bug it was
   exploiting is gone. Say exactly that.
3. **"Three seeds is thin."** Agreed — it is the gate-phase standard for speed.
   Phase 4c expands to seeds 42–46 with 2000 bootstraps for the paper numbers.
4. **"How do you know there's no leakage?"** Four independent locks:
   chronological splits, past-only features, score-before-observe ordering,
   train-only statistics — plus frozen run IDs so a contaminated run can never
   silently replace a clean one. Details: `docs/experiment-protocol.md`.
5. **"Why this LANL subset instead of everything?"** Deterministic stride-30
   case-control subset (25k train / 100k valid / 100k test), identical for all
   scorers, documented in `docs/dataset-protocol.md`. Full 58 days is a
   compute choice, not a selection choice.
6. **"What is score-before-observe, concretely?"** Each event is scored using
   only state from strictly earlier events; only afterwards may it update node
   memory. The model can never score an event with knowledge derived from it.
7. **"Why AP instead of accuracy/F1?"** Attacks are ~1-in-100k: accuracy is 99.999%
   for a model that finds nothing. AP summarises the full precision–recall curve
   (Day 4 videos) and is threshold-independent, so budgets change the operating
   point without changing the ranking.
8. **"What does the alert budget mean?"** The number of alerts per million
   validation events an analyst team can actually triage. Thresholds are picked
   on validation only, then frozen for test.
9. **"Why did standardisation fix a dead ReLU?"** Raw counts (frequency,
   fan-out, recency in seconds) reach magnitudes above 100; one bad batch pushes
   all activations negative and gradients die permanently. Z-scoring keeps inputs
   near unit scale so gradients flow. The v2 constant-score run is the exhibit.
10. **"Isn't the seed instability a failed Phase 0?"** No — Phase 0's gate asked
    whether the *collapse* was fixed (yes, on all seeds) and whether TGN reached
    GRU's ballpark (yes, 0.150 vs 0.153). Instability is a discovered property,
    pre-registered as Phase 1's target, not a hidden embarrassment.
11. **"What is AuthChain and why two benchmarks?"** A synthetic scenario
    generator with held-out attack techniques: it tests *unseen-attack*
    generalisation, which LANL (one intrusion) cannot. Two legs of validity.
12. **"Where does attention go, exactly?"** `_neighbour_matrix`
    (`src/latmove_tgn/models/tgn.py`) currently mean-pools neighbour memories.
    Phase 1 swaps in multi-head attention (query: endpoint memories; keys/values:
    neighbour memories). One variable, everything else frozen.
13. **"Why cut the path ranker?"** Conference scope. Paths stay heuristic;
    paper claims rest on detection, not ranking. Cutting it is a decision,
    recorded before results.
14. **"Can I reproduce a number?"** Pick any run ID: manifest + config + data
    hash + seed reproduce it bit-for-bit on CPU; `validation.json` self-checks
    every artifact. Offer to do one live.
15. **"What if attention fails too?"** Then the contribution is the benchmark,
    the protocol, and a documented negative result on structural models for this
    task — G1′ is written to make that outcome publishable, not shameful.

---

## 6. Five-day prep plan (1 hour/day, from zero)

### Day 1 — Graphs + why ML on them (60 min)
- Watch the opening lecture of Stanford CS224W 2023 (≈45 min, 1.25× speed is
  fine) — what graphs are, why networks appear everywhere:
  <https://www.youtube.com/live/uvrlKxj8HVU>
- Course home for the slides and the lecture list (GNN lectures are 6–8):
  <http://web.stanford.edu/class/cs224w>
- Write down in one paragraph: what are the nodes and edges in *our* project?
  (Answer: hosts are nodes, authentications are timestamped edges.)

### Day 2 — Message passing + attention (60 min)
- "Graph Attention Networks (GAT) in 5 minutes" (the core intuition):
  <https://www.youtube.com/watch?v=SnRfBfXwLuY>
- "Graph Attention Networks (GAT) | GNN Paper Explained" (38 min — how the
  attention coefficients are actually computed):
  <https://www.youtube.com/watch?v=uFLeKkXWq2c>
- Skim the GAT paper intro (§1–2.1, the only part you need):
  <https://arxiv.org/pdf/1710.10903>
- One paragraph: how does attention differ from mean-pooling? (Answer:
  mean-pool weights every neighbour equally; attention *learns* a weight per
  neighbour per decision — exactly our Phase 1 change.)

### Day 3 — Temporal graphs / TGN (60 min)
- "Temporal Graph Networks (TGN) from scratch" — watch Part 1, the theory half
  (≈40 min: dynamic graphs, memory, message/aggregate/update):
  <https://www.youtube.com/watch?v=OstnUeqoKLg>
- Read the TGN paper abstract + Figure 1 (the framework diagram):
  <https://arxiv.org/abs/2006.10637>
- Map it to our code in one paragraph: memory = per-host vector in `tgn.py`,
  message = edge+endpoint encoding, aggregate = **mean-pool today, attention
  in Phase 1**, update = GRU cell.

### Day 4 — Metrics: precision, recall, AP (60 min)
- "Precision-Recall Curve Explained with Simple Examples":
  <https://www.youtube.com/watch?v=ejGCjAVi2Ck>
- "Precision and Recall: A Beginner's Guide" (if the first felt fast):
  <https://www.youtube.com/watch?v=d_ZlJ0CzXOg>
- scikit-learn's Precision–Recall user guide (the AP formula we use):
  <https://scikit-learn.org/stable/auto_examples/model_selection/plot_precision_recall.html>
- Exercise: with attacks at 1-in-100k, explain why accuracy is meaningless and
  what AP 0.15 means (answer: averaged over recall levels, ~15% of what we
  flag is real — the operating-point story for the demo).

### Day 5 — Rehearsal (60 min)
- 20 min: read §3 of this file out loud with a timer.
- 20 min: open `../demo/index.html`, practise the 2-min demo script (§3.6)
  including the sentence "this UI is a mock; the numbers are real."
- 20 min: have someone (or a mirror) fire Q&A from §5 at you until every
  answer fits in one breath.

---

## 7. Glossary (the 20 words reviewers assume you know)

- **Node / edge:** computer / authentication between computers.
- **Temporal (dynamic) graph:** a graph whose edges arrive over time.
- **Embedding / memory vector:** a learned list of numbers summarising a host's history.
- **Message passing:** nodes update themselves from their neighbours' vectors.
- **Mean-pool:** averaging neighbours equally (what we do today).
- **Attention:** learning a per-neighbour weight per decision (Phase 1).
- **Multi-head:** several independent attentions concatenated (different heads
  can watch different behaviour, e.g. recency vs frequency).
- **GRU cell:** a small recurrent update rule for the memory vector.
- **ReLU:** max(0, x); "dead" = stuck outputting 0 forever (our v2 bug).
- **Standardisation (z-score):** (x − mean)/std using *train-only* statistics.
- **Causal feature:** computed from past events only — no peeking.
- **Leakage:** future/label information reaching training or scoring.
- **Chronological split:** train on the past, validate/test on the future.
- **Score-before-observe:** score an event before it may update memory.
- **Alert budget:** alerts allowed per million events (10/100/1000).
- **Threshold:** score cutoff picked on validation, frozen for test.
- **Precision / recall:** fraction of alerts that are real / fraction of real
  attacks alerted.
- **AP (average precision):** area-style summary of the precision–recall curve;
  threshold-independent.
- **Bootstrap CI:** resample-seeds-1000-times interval; non-overlapping
  intervals ≈ a real difference.
- **Ablation:** the same model with one piece removed (names what matters).
- **Gate (G0–G5):** a pre-registered pass/fail rule; the project obeys it even
  when it hurts.
- **Run identity:** the content hash naming a run; results are never overwritten.
