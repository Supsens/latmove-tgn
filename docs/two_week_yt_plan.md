# 14-day YouTube plan for the earlier LANL slice console

This guide follows the [slice console](../web/) and [its own results](../artifacts/lanl-slice/). For Tracepoint, start with the [study roadmap](../STUDY-ROADMAP.md) and [Atlas walkthrough](../START-HERE.md).

**Who this is for:** you, a beginner. **Time:** about **1 hour per day** for **14 days**. **Goal:** explain the project in a viva without memorizing jargon. You will not become a GNN researcher in two weeks. You will understand *your* repo.

**How each day works (do it in this order)**

1. Watch the video (pause, rewind, 1.25x is fine). Stop when the timer says.
2. Open the listed file from the project root.
3. Write 5–8 lines in a notebook: “today I learned… this maps to our code because…”
4. Answer the check questions out loud. If you cannot, rewatch 5 minutes.

**Rules**

- Do **not** skip Week 1. Week 2 files will look like noise otherwise.
- Do **not** try to train Kaggle every day. Understanding beats GPU hours.
- If a video is longer than the slot, **stop at the timestamp**. Finish it later only if you have extra time.
- Keep `artifacts/lanl-slice/paper_numbers1.md` open from Day 11 for the Kaggle slice results.

---

## Big picture (read once, 3 minutes)

Our project is an **intrusion detection system (IDS)**.

- **Computers (hosts)** = **nodes** (dots).
- **Logins / network flows** = **edges** (arrows) with a **time stamp**.
- A **Temporal Graph Network (TGN)** looks at each new arrow and gives a **risk score**.
- High-risk arrows are stitched into a **left-to-right path** (foothold → later hops). That is what the UI shows.
- We compare TGN to **XGBoost**, **Isolation Forest**, and static **GraphSAGE**.
- Data: **LANL cyber1** (Los Alamos lab logs + a red-team file of known attacks).

One sentence for the viva: *“We model the enterprise as a graph that changes in time, score suspicious connections with a compact TGN, and show the analyst a hop path instead of a hairball.”*

---

## Week 1 — ideas (no heavy coding)

### Day 1 — What is lateral movement?

**Watch (8 min):** [Detecting Lateral Movement (SOC Analyst)](https://www.youtube.com/watch?v=Aa62g-8HC4Y)

**Read leftover time:** [IBM — What is lateral movement?](https://www.ibm.com/think/topics/lateral-movement) (skim headings only).

**Do (30 min)**

1. Open `README.md`. Read it once.
2. Open `src/attack_sim/lateral.py`. See `inject_lateral`: it builds a chain starting at `C17693` (the famous LANL foothold host).
3. Draw on paper: Host A → Host B → Host C. Label A = foothold, C = target.

**Check**

- What is the difference between “phishing the first laptop” and “lateral movement”?
- Why does a **path** help an analyst more than a single red row in a table?

---

### Day 2 — Graphs: nodes and edges

**Watch (15 min):** [Intro to Graph Theory | Trefor Bazett](https://www.youtube.com/watch?v=C7YrMRdLkqo)

**Do (35 min)**

1. Open `src/data/schema.py`. Note edge kinds (auth vs flow).
2. On paper, draw 4 computers. Draw 5 arrows (logins). Circle one arrow as “attack.”
3. Write: in our project, **we classify edges** (is this connection bad?), not “is this computer a person.”

**Check**

- Node vs edge, in one sentence each.
- Directed edge: why does login A→B differ from B→A?

---

### Day 3 — Neural networks (intuition only)

**Watch (20 min):** [3Blue1Brown — But what is a neural network?](https://www.youtube.com/watch?v=aircAruvnKk) — **stop at 20:00**. (Full video is ~19–20 min; if you finish early, you are done watching.)

**Do (35 min)**

1. Write: input numbers → layers of weights → output number.
2. In our TGN, the output we care about is **risk** of one edge (0 to 1), not “this image is a 3.”
3. Skim `src/models/tgn.py` **without understanding every line**. Find class `TGN` and method `score`. That is the “output head.”

**Check**

- What does a “weight” learn, in plain language?
- Where in `tgn.py` is the model’s opinion about an edge?

---

### Day 4 — Confusion matrix, F1, ROC, PR-AUC

This day is the most important for the **paper**.

**Watch (16 min):** [StatQuest — ROC and AUC](https://www.youtube.com/watch?v=4jRBRDbJemM)

**Watch if time (12 min):** [ROC AUC vs PR AUC (imbalanced data)](https://www.youtube.com/watch?v=ppkOpF3DOAs) — skip if Day 4 is already 60 min; do it on Day 5 leftover.

**Do (30 min)**

1. Write definitions: TP, FP, FN, TN, **precision** = TP/(TP+FP), **recall** = TP/(TP+FN), **F1** = harmonic mean.
2. Open `artifacts/lanl-slice/paper_numbers1.md`. Copy the TGN row: F1 **0.026**, PR-AUC **0.028**, ROC **0.832**, recall **0.37**, FPR **0.96%**, 79 TP, 5820 FP.
3. Compute: test attacks = 212 / 607,088 ≈ **0.035%**. Random PR-AUC ≈ 0.00035. TGN 0.028 is ~80× random.

**Check**

- Why can ROC look “good” (0.83) while F1 is tiny (0.026)?
- What does 5820 FP mean for a human analyst?

---

### Day 5 — Two baselines: trees vs “weird points”

**Watch (15 min):** [StatQuest — XGBoost Part 1](https://www.youtube.com/watch?v=OtD8wVaFm6E) — **stop at 15:00**. You only need “it is a bunch of small trees added together.”

**Watch (10 min):** search **Isolation Forest clearly explained** (any 8–12 min video is enough). Idea: isolate rare points by random splits.

**Do (30 min)**

1. Open `src/models/baselines.py`. Find XGBoost vs Isolation Forest vs GraphSAGE class names.
2. Write: XGB = supervised (needs labels). IF = unsupervised (no labels). Both look at **one connection’s features**, not “who talked to whom over time.”
3. Remember: local XGB F1 ~0.94 was a **bug** (it cheated using global time `dt`). Never say that number.

**Check**

- Supervised vs unsupervised, one example each from this project.
- Why might a tree ignore the graph structure?

---

### Day 6 — Graph neural networks (message passing)

**Watch (20 min):** [Stanford CS224W — A Single Layer of a GNN](https://www.youtube.com/watch?v=247Mkqj_wRM) — **stop at 20:00**. Listen for: each node sends a **message**, neighbors **aggregate** (mean/sum).

**Optional backup (shorter vibe):** search **message passing graph neural network 10 minutes**.

**Do (35 min)**

1. On paper: node C17693 asks its neighbors “who did I just talk to?” and updates a vector (embedding).
2. Write: GNN = neural net whose input is a **graph**, not a table of independent rows.
3. Skim `src/models/baselines.py` GraphSAGE `node_repr` / `score`.

**Check**

- What is “message passing” in one sentence?
- Why is “who you are connected to” useful for catching a pivot login?

---

### Day 7 — GraphSAGE (our static baseline)

**Watch (17 min):** [Stanford CS224W — GraphSAGE Neighbor Sampling](https://www.youtube.com/watch?v=LLUxwHc7O4A)

**Do (40 min)**

1. Write: GraphSAGE learns a **recipe** “average my neighbors,” so new nodes can still get an embedding (inductive).
2. Our GraphSAGE is **static**: it mostly sees a snapshot, **not** event-by-event time.
3. From `paper_numbers1.md`: GraphSAGE ROC **0.877** (higher than TGN) but PR-AUC **0.002** (much worse). Write why: ROC is easy when 99.96% of edges are benign.

**Week 1 recap (5 min):** explain to a friend: *hosts, edges, TGN vs trees, why PR-AUC.*

---

## Week 2 — this repository

### Day 8 — Why time matters

**Watch (15 min):** search **dynamic graphs vs static graphs machine learning** (pick a 10–15 min talk). Backup: skim the TGN paper abstract only: [arxiv.org/abs/2006.10637](https://arxiv.org/abs/2006.10637) (5 min reading counts as “watch”).

**Do (40 min)**

1. Example: the same two hosts talking at 9am every day vs a 3am login after a new foothold. **Time gap** is a clue.
2. Open `src/models/tgn.py`. Find `TimeEncode` (turns a time gap into a vector) and `memory` (a vector per host that updates).
3. Write: TGN = GNN + **memory of recent events** + **time encoding**. GraphSAGE in our code skips that streaming memory.

**Check**

- Static graph vs temporal graph, one example from logins.
- What is node **memory** for, intuitively?

---

### Day 9 — TGN pieces mapped to `tgn.py`

**Watch (20 min):** search **Temporal Graph Networks Rossi** (author talk). If you cannot find a short one, read pages 1–3 of [arxiv.org/pdf/2006.10637](https://arxiv.org/pdf/2006.10637) instead.

**Do (40 min)** — open `src/models/tgn.py` and tick these:

1. `memory` — one vector per host.
2. `TimeEncode` — cosine of time differences.
3. `last_nbr` — **our shortcut**: we only keep the **last neighbor**, not a full neighbor sampler like Twitter’s TGN. Say this in the viva: **compact TGN**.
4. `score` — risk for an edge.
5. `observe` — after scoring, update memory (the graph “happened”).

**Check**

- After we score an edge, why must we `observe` it?
- What did we simplify vs the original TGN paper?

---

### Day 10 — LANL data and the slice

**Watch (12 min):** search **LANL comprehensive cybersecurity events Kent** or read the dataset page: [csr.lanl.gov/data/cyber1](https://csr.lanl.gov/data/cyber1/).

**Do (45 min)**

1. Open `src/data/preprocess.py`. Follow: load `redteam.txt` → keep events on those hosts → mix auth + flows → **sort by time** → split train/val/test.
2. Open `artifacts/lanl-slice/slice_meta.json`. Kaggle slice: ~4.0M events, 14,007 nodes, 706 labeled attacks (353/141/212).
3. Local demo slice is **smaller** (9,954 nodes). Paper uses **Kaggle**. Demo uses **local weights**. Never mix.

**Check**

- What is `redteam.txt`?
- Why split by **time** (not random shuffle)?

---

### Day 11 — Training, evaluation, honest numbers

**Watch (10 min):** [StatQuest — ROC](https://www.youtube.com/watch?v=4jRBRDbJemM) replay the last 3 minutes on precision vs FPR (imbalance). Optional: [ROC vs PR](https://www.youtube.com/watch?v=ppkOpF3DOAs).

**Do (50 min)**

1. Skim `train/train_tgn.py` (loop: score batch → loss → update).
2. Skim `train/eval_all.py` or `notebooks/kaggle_run.py` (`metrics_row`). Threshold from **validation**, FPR cap 5%.
3. Compare the rows in `artifacts/lanl-slice/paper_numbers1.md`. Which model ranks first on PR-AUC, recall and ROC-AUC in this slice?
4. Alerts/day: ~**1,340** at that threshold. Say: “F1-max is not a SOC cut.”
5. Look at `artifacts/lanl-slice/figures/pr_kaggle.png`.

**Check**

- Name four models and one number each (PR-AUC is enough).
- Why must we not quote Jbeil’s 99% AUC as the same task?

---

### Day 12 — Paths and the inject experiment

**Watch (15 min):** Hopper is the “path” cousin. Skim abstract (counts as video): [Hopper USENIX PDF](https://www.usenix.org/system/files/sec21-ho.pdf) first page. Optional search **Hopper lateral movement USENIX**.

**Do (45 min)**

1. Open `src/detect/paths.py` — `reconstruct_path`: walk forward/back in **time** on high-risk edges.
2. Open `src/detect/explain.py` — English sentence for the UI.
3. Open `artifacts/lanl-slice/inject_path_success.md`: hop recall **0.95**, full chain **0.90**, injected risk 0.44 vs decoys 0.03. This is a separate experiment from LANL F1.
4. LANL labels are mostly isolated auths on **C17693**, so they are weak path labels.

**Check**

- Time-respecting path vs random connected hosts.
- Why inject chains at all?

---

### Day 13 — Run the demo (hands-on)

**Watch:** none required. Use the hour to click.

**Do (60 min)**

1. Terminal 1: `python -m uvicorn app.server:app --host 127.0.0.1 --port 8001`
2. Terminal 2: `cd web` then `npm run dev`
3. Browser: [http://localhost:3000](http://localhost:3000)
4. Click **Replay**, then **Inject lateral movement**. Watch the numbered hops (`web/components/PathDiagram.tsx`).
5. Glance at `app/server.py`: `step` scores events; `launch_attack` queues `inject_lateral`.
6. Screenshot for your report if you still need live photos.

**Check**

- What happens when you inject (queue of fake auths with `y=1`)?
- Why must you not replace `checkpoints/tgn.pt` with Kaggle’s 14k-node file?

---

### Day 14 — Viva story + related work (one page)

**Watch (15 min):** pick **one** from related work, not all:

- Euler idea: snapshot GNN + RNN — search **Euler lateral movement graph NDSS**
- Or read 1 page of `docs/literature_review.md` (Argus vs Jbeil vs us)

**Do (45 min)** — write and say out loud (2 minutes):

1. **Problem:** multi-stage attacks inside a network.
2. **Data:** LANL hosts as a temporal graph.
3. **Method:** compact TGN scores edges; path reconstruction; three baselines.
4. **Result:** TGN PR-AUC 0.028 vs XGB 0.001 vs IF ~0; F1 is low because attacks are 0.035% of test.
5. **Demo:** inject 5 hops, show the path.
6. **Limits:** last-neighbor TGN, 4 epochs, one campaign, C17693, alerts/day too high at F1-max.

Read `docs/limitations.md` once.

**Final check:** record a 2-minute phone video of yourself explaining the six points. If you stumble, that topic is tomorrow’s 20-minute review (after the 14 days).

---

## 14-day calendar (print this)

| Day | Theme | Main video | Repo file |
| --- | --- | --- | --- |
| 1 | Lateral movement | SOC LM video + IBM page | `README.md`, `lateral.py` |
| 2 | Graphs | Bazett graph theory | `schema.py` |
| 3 | Neural nets | 3Blue1Brown ch.1 | `tgn.py` (`score`) |
| 4 | Metrics | StatQuest ROC | `paper_numbers1.md` |
| 5 | XGB + IF | StatQuest XGB 15 min | `baselines.py` |
| 6 | GNN layer | CS224W 7.2 (20 min) | GraphSAGE in `baselines.py` |
| 7 | GraphSAGE | CS224W 17.2 | PR-AUC vs ROC |
| 8 | Time | TGN abstract | `TimeEncode`, `memory` |
| 9 | Compact TGN | Rossi talk or PDF pp.1–3 | all of `tgn.py` |
| 10 | LANL slice | cyber1 page | `preprocess.py`, `slice_meta.json` |
| 11 | Train / eval | ROC vs PR | `kaggle_run.py`, figures |
| 12 | Paths | Hopper abstract | `paths.py`, inject results |
| 13 | Demo | — | `server.py`, `web/` |
| 14 | Viva | literature 1 page | `limitations.md` |

---

## Mini glossary (stick on the wall)

- **IDS** — software that flags suspicious activity.
- **Lateral movement** — attacker hops from the first compromised host to others.
- **Node / edge** — host / communication.
- **Embedding / memory** — a list of numbers describing a host right now.
- **Threshold** — if risk ≥ this, call it an alert.
- **FPR** — fraction of benign edges we wrongly flag.
- **PR-AUC / AP** — ranking quality when attacks are rare (use this).
- **ROC-AUC** — ranking including easy true-negatives (can look too good).
- **Compact TGN** — our TGN with last-neighbor only.

---

## If you only have 7 days

Do Days **1, 2, 4, 6, 9, 11, 13**. Skip the rest until after the viva.

---

## Extra (only after 14 days)

- Full 3Blue1Brown chapter 2 (gradient descent): [https://www.youtube.com/watch?v=IHZwWFHWa-w](https://www.youtube.com/watch?v=IHZwWFHWa-w)
- Full CS224W GNN lecture (76 min): [https://www.youtube.com/watch?v=ZfK4FDk9uy8](https://www.youtube.com/watch?v=ZfK4FDk9uy8)
- TGN paper: [https://arxiv.org/abs/2006.10637](https://arxiv.org/abs/2006.10637)
- Your literature PDF: `docs/literature_review.pdf`
