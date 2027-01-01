# TRAIL: finding intruders who move from computer to computer

**Team 05 · Major Project Phase II · Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks**

An intruder with stolen accounts logs in from one computer to the next. Each login looks normal, so nobody notices. TRAIL learns the habits of every computer and account with a temporal graph neural network. It needs no examples of attacks. It adds up small surprises along a path of logins and shows the whole path as one case. A second rule counts unusual logins that come at the same time, because a swarm of AI agents leaves no path. A person decides what to do.

**[Slides](Review1_Jan2027/presentation/TRAIL_Phase2_Review1.pdf) · [Easy guide](Review1_Jan2027/guide/TRAIL_Easy_Guide.pdf) · [Paper draft](Review1_Jan2027/paper/main.pdf) · [Code, results and all files](Review1_Jan2027/README.md)**

![The TRAIL console has caught a practice attack after 6 of 7 steps](Review1_Jan2027/screenshots/caught.png)

## Run TRAIL on Windows

1. Download this repository (**Code**, then **Download ZIP**) and unzip it. It is large: almost 800 MB.
2. Double-click `Review1_Jan2027/prototype/Install.cmd` once. It needs Python 3.10 or newer and the internet.
3. Double-click `Review1_Jan2027/prototype/Start-Prototype.cmd`. From now on no internet is needed.
4. Press **Simulate an attack**. Choose one intruder or a swarm of AI agents.

The practice attacks are invented login records inside real, recorded logins. Nothing touches a real network.

## What we measured

| Question | TRAIL | Compared with |
|---|---|---|
| How many steps of an attack does it rebuild? (72 attacks planted in real logins) | **42%** | 14%, alert first and link later |
| How many alarms a day does it raise when we allow 20? | **5.5** | |
| How many simulated swarms of 12 or 24 AI agents does it find? | **71%** | 2%, without the second rule |
| Attack types it never saw, UNSW data, attackers on usual routes (average precision) | **0.73** | 0.58, plain temporal graph network |
| The same on the CICIDS2018 data | 0.19 | **0.35**, plain temporal graph network |

**Limits.** Most logins of the real attack in the LANL data are missed: our cases contain 1.2% of them. On the original UNSW addresses the plain network is better (1.00 against 0.56). A model trained with attack labels (XGBoost) is better on UNSW and CICIDS2018. The swarms are simulated. No company has tried TRAIL yet. The paper is prepared, not submitted.

---

## Earlier work: Tracepoint Atlas

Tracepoint Atlas is our earlier system, from December 2026. It stays here with its evidence.

Tracepoint ranks host-to-host sign-ins for investigation. Atlas lets you follow a sequence of logins, see why individual events triggered alerts, and compare how different methods reconstruct a path under a limited review budget.

**[Demo walkthrough](START-HERE.md) · [Project checklist](astra_6.3_plan.md) · [Research evidence](research/README.md) · [Manuscript source](paper/atlas/source/main.tex) · [Earlier editions](docs/editions.md)**

### Run the demo

Download [Tracepoint-Atlas.html](delivery/atlas/Tracepoint-Atlas.html) using **Download raw file** on GitHub, then open the saved file in a current browser. The page includes its data, models and fonts. It works offline without installing Python, Node.js or the LANL datasets.

On Windows, you can also double-click [Start-Atlas.cmd](Start-Atlas.cmd) in the checkout. Choose **Walkthrough**. The opening case has five simulated sign-ins and three alerts. Only two steps form the predicted path. Select **Inspect path** to see which two.

**Status · 30 December 2026.** The standalone viewer and sampled command-line scorer are ready to demonstrate. The uninterrupted LANL evaluation, final paper and review package are still in progress. The Windows ZIP in `delivery/atlas/` contains an earlier build. Use the standalone HTML for the current demo.

### How the research works

1. **Represent the network.** Each sign-in is a directed edge between two hosts at a recorded second. The paired Atlas models use the current event and up to four earlier sign-ins per endpoint. The joint model also uses traffic that finished on the same directed pair during the preceding 30 minutes.
2. **Score before updating history.** Events at the same second share the same past. A validation cutoff turns scores into alerts. Reviewers can hide history or flow inputs to see how the score changes.
3. **Evaluate events and paths separately.** LANL provides annotated sign-ins. AuthChain simulations provide complete ordered paths. A separate service study uses transaction receipts to check whether two events belong together. A high score is a lead for review; it cannot establish compromise or attribution.

### What the evidence shows

| Question | Observed result | Evidence |
|---|---|---|
| Did adding flow features help? | Across three seeds, mean average precision was **0.6529** for sign-ins alone and **0.6537** with flows. None of the 50 tags in the enriched 250,050-event test had matching flow context. | [Paired models and coverage](research/atlas_joint/README.md) |
| Does the review budget change the comparison? | At 100 reviews the temporal graph model retrieved **34/50** tags and the history tree **25/50**. At 500 reviews they retrieved **36/50** and **40/50**. Two recurring sources accounted for all test tags. | [Event ranking audit](research/atlas_events/README.md) |
| Does the sample reflect a larger queue? | Across seven selected intervals, restoring omitted history lowered average precision for all three frozen fits. Expanding the queue to **12,550,270** sign-ins lowered it again. | [History replay](research/atlas_stream/README.md) |
| Can the model recover a whole path? | In 20 reviews, linkage with TGN recovered a mean of **16.89** and **14.81** of 120 simulated paths across the two full configurations. Linkage alone recovered **16.52** and **13.72**. | [100 simulated timelines](research/atlas_replication/README.md) |
| Did the alert rules transfer? | On 3,448 eligible Unraveled sign-ins, all six frozen fits missed all **27** stage tags. None of those tags had two distinct, explicit endpoint addresses. | [14-file transfer audit](research/atlas_unraveled/README.md) |

Average precision measures how highly tagged events rank. Untagged events have unknown incident status. These studies use different populations and labels; compare methods within the same study. The [continuous evaluation protocol](research/atlas_continuous/PROTOCOL.md) defines the next test of sampling and history effects.

### Run from source

Use the repository root for these PowerShell commands. Python **3.11** is pinned for development; the package supports 3.11 and 3.12. Large Windows distributions use [Git LFS](https://git-lfs.com/). The standalone HTML is tracked directly.

#### Score a bundled example

The [batch scorer](research/atlas_cli/README.md) uses the Python standard library. Supply a new output directory on each run.

```powershell
python -B -S research/atlas_cli/review.py research/atlas_cli/fixtures/routine.jsonl --out "$env:TEMP/atlas-example" --reads 12
```

Open `review.md` or `review.json` in the new temporary folder. The routine fixture contains 12 sign-ins and three flow records and produces zero alerts. Compare it with the [saved report](research/atlas_cli/example/review.md). Use only authorized, de-identified logs and keep private inputs and reports outside the repository.

#### Open the optional analyst journal

Install [uv](https://docs.astral.sh/uv/) and set up the environment once on a fresh checkout:

```powershell
uv sync --locked --extra dev
.\Start-Tracepoint.cmd
```

Open [127.0.0.1:8025](http://127.0.0.1:8025/) to review historical cases, assign them, save notes and export decisions. The journal persists under `runtime/tracepoint/`. Use `Ctrl+C` in the launcher window to stop the server. [Practice cases and a separate demo database](START-HERE.md#try-the-analyst-journal) · [Technical guide](docs/phase2/mentor-workbench.md)

#### Verify without training

```powershell
python -B -S research/atlas_joint/verify.py
python -B -S research/atlas_replication/verify.py
python -B -S research/atlas_cli/verify.py
.\.venv\Scripts\python.exe -m pytest -q tests/test_tracepoint_atlas.py tests/test_atlas_review.py
```

These commands check saved evidence and selected application and packaging behavior. [More checks, including the browser test](research/README.md#verification) cover additional studies. The original LANL archives are required for a fresh full replay.

### Find the right files

| Task | Start here |
|---|---|
| Continue the current work | [Astra checklist](astra_6.3_plan.md) · [Research index](research/README.md) · [Draft LaTeX](paper/atlas/source/) |
| Change the offline viewer | [UI modules](demo/atlas/) · [HTML builder](scripts/build_atlas.py) · [Standalone output](delivery/atlas/) |
| Work on the journal | [Console](demo/ops-console/) · [FastAPI server](scripts/tracepoint.py) · [Tests](tests/) |
| Explore models and earlier experiments | [Python package](src/latmove_tgn/) · [Configurations](configs/) · [Dashboard and GPU guide](docs/getting-started.md) |
| Find earlier papers, kits and results | [Edition index](docs/editions.md) · [Phase I hand-in](submission/START_HERE.md) · [Evidence archive](results_final_delivery/README.md) |
| Prepare for a presentation | [Study roadmap](STUDY-ROADMAP.md) · [Workbooks and presenter notes](study-material/) |

See the [repository map](docs/repository-map.md) for the older `app/`, `web/` and `dashboard/` projects, data locations and rebuild commands. Keep archived evidence in place: several analyses check exact paths and file hashes.
