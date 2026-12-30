# Tracepoint Atlas · Project checklist

**Team 05** · Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks

**Updated 12 December 2026, 23:47 IST.** The offline prototype works. The paper is in review. Downloading the full LANL archives is the longest remaining dependency. This checklist marks a result complete only after checking its output. A working script by itself does not count as an experiment.

[Open the prototype](delivery/atlas/Tracepoint-Atlas.html) · [Start here](START-HERE.md) · [Manuscript source](paper/atlas/source/main.tex) · [Research](research/)

## 1. Scope and research

- [x] Read the submitted abstract and preserve its title, authors, host graph, sign-in and network-flow inputs, risk scores, alerts, explanations and path metrics.
- [x] Review prior research on temporal graph detection, login paths and evaluation bias. [Literature](research/atlas_review/literature.md) · [Dataset review](research/atlas_review/datasets.md) · [Validity checks](research/atlas_review/validity.md)
- [x] Separate event labels, documented routes, exact simulated event sequences and benign transaction receipts. Each measures a different outcome.
- [x] Use twelve specialist subagents in batches. The session supports three working alongside the main agent.
- [x] Check the revised flow validity filters, tag keys and whitespace handling on constructed examples and the pilot. The scores match the original pilot byte for byte.
- [ ] Resolve remaining [independent manuscript checks](research/atlas_review/manuscript_check.md) and the sensitivity of joint inputs to timestamp ties.

## 2. Results with evidence

- [x] Reproduce six [paired LANL models](research/atlas_joint/README.md) and check prior flow availability. The enriched test contains 250,050 events and 50 tags.
- [x] Compare event retrieval at fixed budgets and test prior-source recurrence. [Event audit](research/atlas_events/README.md) · [Model inventory](research/atlas_lanl/README.md)
- [x] Replay seven selected LANL intervals on 12,550,270 recorded sign-ins. [History restoration](research/atlas_stream/README.md)
- [x] Test which prior events change scores and isolate the effect of message ages. [Retention](research/atlas_retention/README.md)
- [x] Compare TGN, GRU, XGBoost and GraphSAGE on four withheld simulated families. [Family results](research/atlas_families/README.md) · [Static baseline](research/atlas_static/README.md)
- [x] Withhold entire authentication and logon-type combinations and control for training volume. [84 new fits](research/atlas_novelty/README.md)
- [x] Test identity sensitivity and rank paths with all families present. [Account changes](research/atlas_stress/README.md) · [Mixed queues](research/atlas_decoder/README.md)
- [x] Repeat the path experiment on 100 fresh simulated timelines and their paired sparse versions. [Replication](research/atlas_replication/README.md)
- [x] Check authorization lookalikes with fixed rankings. Verify [1,200 conditional distributions and 200 bounds](research/atlas_exchange/README.md) across 100 simulated futures.
- [ ] Investigate differences between archived and fresh TGN model fits and document the limits of numerical reproduction.
- [x] Score Synthetic Enterprise, RBA and the earlier Unraveled sample. [Transfer](research/atlas_public/README.md) · [History checks](research/atlas_external_history/README.md)
- [x] Recover all 14 Unraveled authentication exports and verify the original ten-file results. [3,448 eligible sign-ins](research/atlas_unraveled/README.md)
- [x] Check what the PicoDomain sensors recorded and keep benign service linkage separate. [PicoDomain](research/atlas_route/README.md) · [Service receipts](research/tracepoint_atlas/README.md)

## 3. Continuous enterprise evaluation

- [x] Freeze the [30-day evaluation design](research/atlas_continuous/PROTOCOL.md) before scoring the uninterrupted stream. This is a local design record.
- [x] Verify the annotation archive, pilot history and flow joins. Reproduce all six existing fits on the sampled inputs.
- [ ] Download and verify the complete authentication archive against its earlier SHA-256.
- [ ] Download and verify the complete network-flow archive against its earlier SHA-256.
- [ ] Count all eligible events, verify the chronological splits and resolve annotation ambiguity.
- [ ] Fit the models with complete histories, replay the test interval and compare all 15 scorers. Check daily ranks, threshold ties, delay, false-positive rate and workload.
- [ ] Check how much reversing the final ordering of otherwise tied records changes input flow summaries, ranks and decisions.
- [ ] Compare both orders of restoring history and expanding the evaluation queue. [Factorial design](research/atlas_factorial/DESIGN.md)
- [ ] Quantify sampling bias with scores held fixed. [Competition design](research/atlas_competition/DESIGN.md)
- [ ] Compare blind and tag-retaining histories at the same sample size with 12 paired schedules and 72 refits. [Write selection](research/atlas_writes/PROTOCOL.md)
- [ ] Evaluate the new weights on each external dataset without tuning on that dataset. [Transfer design](research/atlas_new_transfer/design.json)
- [ ] Verify all 58 days of the public authentication release independently, including the 28 days beyond the main design.
- [x] Verify the [pre-campaign pipeline](research/atlas_precampaign/README.md) on 4,138 independent histories and every nonconstant binary assignment to a six-event ranking with ties.
- [ ] Fit the [pre-campaign detector](research/atlas_precampaign/DESIGN.md) without incident labels, calibrate before hour 41 and evaluate all subsequent remote logins.
- [ ] Verify compressed result ledgers and document exactly how to rerun each analysis.

## 4. Working software

- [x] Build an offline interface with an interactive timeline, step-level explanations, a review queue, model controls, local log input and JSON export. [Launch](Start-Atlas.cmd)
- [x] Test 266 LANL examples and 1,800 history interventions against the recorded model calculations.
- [x] Let reviewers open individual simulated timelines and inspect gains and failures. Verify 3,000 complete rankings, 6,000 review budgets and 7,200 path decisions in the comparison controls.
- [x] Show the full Unraveled source audit. Verify navigation and interactions on two desktop sizes and two phone sizes.
- [x] Cross-check the [Python batch scorer](research/atlas_cli/README.md) against 266 archived decisions, 2,648 path positions and independent browser calculations. [Example report](research/atlas_cli/example/review.md)
- [ ] Verify the continuous model option in both versions and include the scorer in the offline review archive.
- [ ] Add continuous history, calibration, ranking and sampled-write comparisons to the prototype.
- [ ] Complete final keyboard, phone, tablet and desktop checks. Preserve representative screenshots and results.
- [ ] Rebuild and test the Windows package against the final offline file.

## 5. Paper and handoff

- [x] Create editable LaTeX with data-derived tables, vector figures, references, limitations and a supporting analysis.
- [ ] Revise the introduction, abstract, findings and conclusion after the 30-day checks. Connect every numerical claim to its correct population.
- [ ] Check every PDF page and rebuild the source archive in a clean directory.
- [ ] Write a short demonstration guide, examples, QA record and reproducibility instructions.
- [ ] Verify the offline review ZIP after extraction and publish local SHA-256 checksums.
- [ ] Save final links in this file, preserve earlier project editions and request normal Windows shutdown after all work is saved.

## Decisions for the authors before any submission

- [ ] Confirm the author list, affiliations, corresponding author, contributions, acknowledgments, funding, conflicts, data terms and AI-use disclosure.
- [ ] Choose the journal and adapt the files to its current author instructions. Obtain all authors' approval before submission.

The software is a research prototype. LANL annotations do not establish a linked incident sequence. Exact malicious path recovery is tested in simulation. No journal decision or external submission is claimed.
