# Tracepoint Atlas | Team 05

[Project checklist and open decisions](astra_6.3_plan.md)

**Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks**

1. Open [Tracepoint Atlas](delivery/atlas/Tracepoint-Atlas.html) in a current desktop browser. On Windows you can also double-click `Start-Atlas.cmd`. Choose **Walkthrough** for a guided replay.
2. Read the [paper](delivery/atlas/Tracepoint.pdf) or get the [editable source](delivery/atlas/Tracepoint-LaTeX.zip). The enterprise evaluation measures retrieval of annotated logins. The family experiments measure reconstruction of simulated incident sequences.
3. Use [the demonstration guide](delivery/atlas/README.md) to explain the models and their limits. The [review kit](delivery/atlas/Tracepoint-Atlas-Review.zip) includes portable checks. The [test record](delivery/atlas/QA.md) describes what was verified.
4. For the additional analyst journal, extract [the Windows workstation](delivery/atlas/Tracepoint-Atlas-Windows.zip) and open `OPEN-ATLAS.cmd`. These versions and all archived studies can coexist.

## Other material

New to the project? Start with the [one-week study roadmap and optional second week](STUDY-ROADMAP.md). It pairs each concept with the code, an exercise, and a question to practise for your presentation. Printable workbooks: [Week 1](study-material/Tracepoint-Week-1.pdf) and [optional Week 2](study-material/Tracepoint-Week-2.pdf).

## Earlier journal paper
# Final major project | Team 05

New to the project? Start with the [one-week study roadmap and optional second week](STUDY-ROADMAP.md). It pairs each concept with the code, an exercise, and a question to practise for your presentation. Printable workbooks: [Week 1](study-material/Tracepoint-Week-1.pdf) and [optional Week 2](study-material/Tracepoint-Week-2.pdf).

## Major-project journal paper

[Read the journal paper](delivery/journal/Tracepoint-Journal-Paper.pdf), [edit its LaTeX source](delivery/journal/Tracepoint-Journal-LaTeX.zip), or [extract the final Windows prototype](delivery/journal/Tracepoint-Journal-Windows.zip) and open **OPEN-TRACEPOINT.cmd**. Choose **Inspect verified paths** to compare controlled and external results. The [standalone study viewer](delivery/journal/Tracepoint-Paths.html) also opens directly in a browser.

## Present the verified-path study

Read the [paper](delivery/observed-edition/Tracepoint-Paper.pdf), open the [interactive comparison](delivery/observed-edition/Tracepoint-Paths.html), or [extract the Windows kit](delivery/Tracepoint-Observed-Paths.zip). In the workstation, choose **Inspect verified paths**. The default view shows the prospectively collected eight-route holdout. Compare the fitted ranker with the native-time baseline, then select a transaction to inspect both recorded authentication events and the reason it appeared or disappeared from the queue. [Run the independent receipt check](delivery/observed-edition/README.md).

## Earlier authentication continuity study

Open the [updated paper](delivery/continuity-edition/Tracepoint-Paper.pdf) and [interactive study](delivery/continuity-edition/Tracepoint-Study.html). The study follows the misses in the original review queue, compares four models on fresh draws and tests them on real LANL authentication records. [Launch Tracepoint](Start-Tracepoint.cmd) and choose **Explore archived study**, or [extract the full Windows kit](delivery/Tracepoint-Continuity-Edition.zip) to present on another PC. [Run the scorer on a normalized log](delivery/continuity-edition/README.md).

## Earlier eight-draw review edition

Start with the [new research paper](delivery/review-edition/Tracepoint-Paper.pdf) and the [three-minute demonstration](delivery/review-edition/README.md). On this PC, [launch Tracepoint](Start-Tracepoint.cmd) and choose **Open guided investigation**. For another Windows x64 machine, [take the complete offline review kit](delivery/Tracepoint-Review-Edition.zip), extract it, and double-click **OPEN-TRACEPOINT.cmd**.

The [interactive budget figure](delivery/review-edition/Review-Budget-Explorer.html) shows every replication draw, and the [score audit](delivery/review-edition/Tracepoint-Score-Audit.zip) lets a reviewer check exact event matches independently. The [editable source](delivery/review-edition/Tracepoint-LaTeX-Source.zip) contains both paper figures and their input tables.

## Earlier studies and submissions

**Kev follow-up on the same real-incident cohort:** [10-model comparison, findings and local rerun](research/guide_kev_v1/README.md). Highest observed AP: 0.3491 for the hybrid, versus 0.3489 for its matched logistic control; no demonstrated incremental AP benefit from adding Kev.

**Real incident validation, November 25:** [Microsoft GUIDE results and two-page paper addendum](research/guide_org_v1/README.md). This tests incident triage at unseen organizations, separately from the path-detection experiments. The addendum and its results can be rebuilt using [Rebuild-GUIDE-Triage.cmd](Rebuild-GUIDE-Triage.cmd).

**November submission:** [Final Phase 3 paper, prototype and results](delivery/phase3/README.md). On this PC, double-click [Run-Final-Project.cmd](Run-Final-Project.cmd). If the submission results folder is missing, it is rebuilt before the analyst demo opens. The older review material below is retained for provenance.

**Registered title:** Temporal Graph Neural Networks for Lateral Entry Attacks and Path Detection and Generalization to Unseen Attacks.

**What the project demonstrates:** ranking potential lateral entry in internal sign-ins, testing how many labeled paths are recovered in order, and evaluating technique families excluded from fitting. The local console supports an analyst's investigation. No source here establishes where a real attacker first entered an enterprise; the second publisher's dataset is a simulation.

| For your mentor | Open |
|---|---|
| Read the research paper or edit its source | [Paper PDF](paper/final/Tracepoint-Research-Paper.pdf) · [Self-contained LaTeX source](paper/final/Tracepoint-LaTeX-Source.zip) |
| Use the application here or on another Windows x64 PC | [Local launcher](Start-Tracepoint.cmd) · [Extractable offline app](delivery/Tracepoint-Windows-x64.zip) |
| Inspect and regenerate the paper's comparison tables | [Results and definitions](delivery/results/README.md) · [Rebuild command](Rebuild-Final-Results.cmd) |
| Share the paper, tables and prototype screenshots together | [Research review packet](delivery/Research-Review.zip) · [SHA-256 checksums](delivery/SHA256SUMS.txt) |
| Confirm exactly what was tested for this handoff | [Final verification, model identities and limitations](delivery/FINAL-VERIFICATION.md) |
| Reproduce the additional blind multi-host test | [PicoDomain findings and evidence](docs/research/blind-multihost.md) · [One-click rerun](Rebuild-Blind-Multihost.cmd) |
| Plan the next submission | [Phase 3 implementation plan](docs/superpowers/plans/2026-11-25-phase3.md) · [Project review and design decisions](docs/superpowers/specs/2026-11-25-phase3-review-and-design.md) |

To rebuild the PDF and editable source ZIP from the project, double-click [Rebuild-Research-Paper.cmd](Rebuild-Research-Paper.cmd). It uses the installed TeX tools, verifies the sources from a fresh extraction, and creates a new output folder without replacing the paper you are presenting.

## 1. Run the application

On this computer, double-click **[Start-Tracepoint.cmd](Start-Tracepoint.cmd)**. It opens a local service at `http://127.0.0.1:8025`. For another Windows x64 computer, extract the entire **[offline prototype ZIP](delivery/Tracepoint-Windows-x64.zip)** to a short writable path, then double-click **OPEN-TRACEPOINT.cmd**. The ZIP includes a CPU model, Python runtime and dependencies. Do not open the HTML directly.

**Two things worth showing your mentor:**

1. In **Alert inbox**, search `12428700`. Investigate `C1737 → C2106`: compare its trigger and preceding evidence, assign the case, record a disposition and note, reload, then export. Seven historical alerts, 64 hosts and 87 observations are available on first launch. These are archived LANL records, not discoveries on this laptop.
2. In a fresh practice database, choose **Import log → Preview five-record example → Import 5 records**. The first step is read-only; the last actually scores and journals five sanitized records using the frozen model. Initial scores are warm-up observations. Expect **five new observations, zero new alerts**; repeating them is idempotent. New operating observations can also arrive from your authorized anonymized JSONL exports. A distinct, named three-failure rule can create a case even during model warm-up.

Starting a separate practice workspace: `.\Start-Tracepoint.cmd --port 8031 --db .build/mentor-practice/ops.sqlite`. Stop the app with Ctrl+C in its launcher window. The [technical walkthrough](docs/phase2/mentor-workbench.md) covers the API, clock semantics, evidence origins, storage, tests and screenshots. No cloud account, real login attempts or endpoint monitoring is needed for this demonstration. Paper results are not served by the application.

**Use an existing Windows sign-in export:** select an authorized Event Viewer **XML** file in **Import log**. Tracepoint recognizes Security events 4624/4625, replaces host and account identifiers with workspace-specific aliases, preserves observed times, and tells you how many events were skipped. Nothing is added to the case journal until you choose Import. The service never reads the computer's Security log itself. Store real logs and workspaces outside cloud-synced folders if required by your organization's policy.

## 2. Read the research evidence

For the multi-source question, start with [the three-minute defense](docs/phase2/multisite-defense.md) and [all six model rankings](delivery/results/multisite/ranking.csv). Two training regimes (LANL and LANL + the independent simulation) were evaluated on two never-used publishers. Use [the new read-only companion](Start-Multisite-Shadow.cmd) for the three-model replay of case 13438830; use the normal analyst workbench for review, disposition and export.

Start with the [new-dataset ranking](delivery/results/new_datasets/ranking.csv) and [coverage and label definitions](delivery/results/new_datasets/coverage.csv). Read each source separately. The new supervised temporal GNN ranked first on the prepared LANL test among five matched methods, but its LANL cutoff did not transfer to independent SSH data. The [complete supervised comparison](delivery/results/supervised_shadow/comparison.csv) reports alert counts as well as ranking. The offline [shadow launcher](Start-Shadow-Evaluation.cmd) scores an authorized sanitized export without opening cases or changing the analyst journal; see [input format and demo](docs/phase2/shadow-scoring.md).

To demonstrate regeneration, rename **only** `delivery/results` to a fresh backup name such as `delivery/results-before-demo`, then double-click the root **Rebuild-Final-Results.cmd**. It verifies the retained inputs and recreates `delivery/results` offline. If the folder still exists the launcher refuses to overwrite it. To keep both copies unchanged, run `.\Rebuild-Final-Results.cmd --out delivery/mentor-rebuild-01` from the project root, using a new output name each time. **Keep the source archives and project environment**; do not remove `results_final_delivery` or any dataset/run directories. This demonstration recomputes tables from saved evidence; it does not pretend to retrain multi-hour experiments in a few seconds.

The [research evidence index](results_final_delivery/README.md) separates LANL full-stream results, outcome-enriched panels, feature ablations, frozen hybrids and external transfer. They are different scientific questions: don't concatenate their metrics into one leaderboard. The paper's conclusion is measured, not a claim that TGN or Kev always wins.

For presentation-ready vector figures, open [full prepared LANL](delivery/results/figures/lanl_full_ap.svg), [LANL Kev panel](delivery/results/figures/lanl_kev_panel_ap.svg), or [full public simulation](delivery/results/figures/external_synthetic_full_ap.svg). Each plot uses one cohort and shows its positive prevalence as a reference; don't compare bar lengths between these figures as if they came from the same task.

For the cross-site question, use the [external rank matrix](delivery/results/figures/new_dataset_ranks.svg) and its [presenter's guide](docs/phase2/external-ranking-guide.md). Each row is ranked separately; the Unraveled remote-only sensitivity repeats a subset of its all-logon row.

**Presentation notes:** Explain why chronology prevents future events from entering earlier TGN state. Define average precision as a ranking measure and distinguish it from the precision and recall of the threshold selected on validation. Compare only arms on the same records and label definition. The 1,050-row LANL panel deliberately includes all 50 annotated events plus 1,000 unmatched observations; its nonweighted AP is not full-stream AP. A fine-tuned *decision head* does not mean that the whole Kev backbone was fine-tuned.

| Mentor question | Evidence-based answer |
|---|---|
| Did tuning Kev help on LANL? | On the [same 1,050 test-panel events](delivery/results/lanl_kev/test_panel.csv), AP rose from **0.0814 to 0.3028**. Logistic regression using the same 256 fit examples and 11 fields reached **0.7700**. |
| Does mixing XGBoost and TGN always help? | On the [full prepared LANL test](delivery/results/lanl_flow/matched_full.csv), supervised XGBoost scored **0.6317 AP**, the fixed blend **0.0641**, and base TGN **0.0019**. Label access differed between arms. |
| Could Kev improve an analyst's existing queue? | On the [152 test alerts selected by the frozen XGBoost rule](delivery/results/lanl_kev/frozen_queue.csv), keeping the original XGBoost order gave **0.8320 AP**. Reranking with tuned Kev gave **0.2661**. Only 37 of the 50 test annotations reached the queue. |
| Is the second dataset a real independent enterprise? | No. It is an independent publisher's [90,000-event simulation test](delivery/results/external_synthetic/full_test.csv). XGBoost scored **0.9629 AP**; GraphSAGE **0.7656**; base TGN **0.4827**. |
| What happened to the Phase 2 frozen experts (STAR-TGN Hybrid v3)? | On the [90,000-event simulation](delivery/results/external_synthetic/full_test.csv), the learned gate reached **0.7537 AP** vs **0.4916** for an equal mean of the same frozen attention-TGN and GRU. GRU alone scored **0.7559**. On LANL, the gate narrowly beat the mean at seed 42 (**0.02335 vs 0.02288**) and lost at seed 43 (**0.00086 vs 0.00256**). |
| Does base TGN help a learned logistic–XGBoost stack? | On the [full matched records](delivery/results/logistic_tgn_fusion/comparison.csv), adding base TGN raised LANL AP from **0.4494 to 0.4630** and reduced unmatched reviews by **66** for the same count of **41/50** matches. It did not improve AP on the simulation (**0.96246 vs 0.96245**) or beat raw XGBoost on either cohort. This is a separate experiment, not STAR-TGN. |
| Did a frozen Kev head transfer to the simulation? | On the [same 512 uniform test events](delivery/results/external_synthetic/kev_uniform_panel.csv), released Kev achieved **0.4075 AP**, LANL-tuned Kev **0.5257**, and the frozen matched logistic control **0.8169**. This panel is not a 90,000-event result. |
| Did the TGNN detect paths from an attack family absent from training? | On [four held-out families per fixture](delivery/results/authchain_path/family_comparison.csv), base TGN touched **20/600** and **18/600** path replays. None of the three seeds with saved predictions recovered a complete path in either fixture. Two exact hits appear only in the second fixture's historical seed-46 index, and cannot be independently reconstructed. The denominator repeats the same 120 labeled paths per fixture across five seeds. |

**What to say about the title:** A TGNN can rank potential lateral entry on internal host-to-host authentications. On the archived synthetic paths, finding a suspicious event was easier than recovering the whole path. The four-family holdout tests whether the detector transfers to a family excluded from fitting and validation. Neither a LANL annotation nor a simulation proves the attacker's first access or generalization to previously unseen attacks at a real organization. The STAR frozen-expert detector and the supervised logistic stack are separate event-ranking comparisons.

**Demonstrate a path in the local app:** Search the Alert inbox for **13438830**. Its **Observed two-hop context** links two different earlier observations to the same trigger, with source, times and event IDs. Compare **12428700**, where no qualifying predecessor exists. These are analyst leads; reference-labeled path recovery is measured in the [separate research tables](delivery/results/authchain_path/seed_cells.csv), not on the app screen.

## 3. Before a journal submission

The mentor-ready project paper is not itself a journal submission. Have every author and the guide review the claims, author details, disclosure of AI assistance, dataset terms and target-journal format. Do not publish private notebook logs, credentials or analyst data. See the [fee-free publication routes](paper/phase2/JOURNAL-OPTIONS.md). No journal submission, payment or public upload is part of this handoff.
