# Tracepoint Atlas · Project checklist

**Team 05** · Temporal Graph Neural Network for Detecting Multi-Stage Lateral Movement and Generalizing to Unseen Network Attacks

**30 December 2026 · Pre-commit audit: 27/51 complete, 24 open** (22 project tasks and 2 author decisions). The standalone viewer works with archived results. The manuscript is a draft. The continuous LANL results and final Atlas release are still pending.

[Open the prototype](delivery/atlas/Tracepoint-Atlas.html) · [Start here](START-HERE.md) · [Manuscript source](paper/atlas/source/main.tex) · [Research index](research/README.md)

| Section | Complete | Open | Next priority |
|---|---:|---:|---|
| 1. Scope and research | 5/6 | 1 | Reconcile the [manuscript review](research/atlas_review/manuscript_check.md) and check timestamp ties. |
| 2. Results with evidence | 13/13 | 0 | Keep [archived and refitted models](research/atlas_lineage/README.md) separate. |
| 3. Continuous enterprise evaluation | 3/15 | 12 | Restore the [LANL inputs](data/raw/download_receipt.json) and verify the event counts before scoring. |
| 4. Working software | 5/9 | 4 | Check the [continuous export](research/atlas_continuous/examples.py) in both scorers, then repeat QA and rebuild Windows. |
| 5. Paper and handoff | 1/6 | 5 | Revise the draft after scoring, then [verify the extracted review kit](scripts/verify_atlas_review.py). |
| Author decisions | 0/2 | 2 | Confirm [declarations](paper/atlas/source/declarations.tex), venue and approvals. |
| **Total** | **27/51** | **24** | Partial work stays open until its output is verified. |

**Timeline**

- **12 December · 26/51.** The previous checklist recorded sampled results, seven selected LANL intervals and a [30-day protocol](research/atlas_continuous/PROTOCOL.md). The pilot covered only an early prefix.
- **30 December · 27/51.** The [offline browser checks](scripts/verify_atlas.cjs), [sampled CLI](research/atlas_cli/verify.py), [archived joint checks](research/atlas_joint/README.md) and [lineage verifier](research/atlas_lineage/verify.py) passed. Only the investigation of differences between TGN fits changed status. No new models were trained for this audit.
- **Next.** Verify the raw files, then run the 30-day study and its follow-ups. The separate [58-day authentication study](research/atlas_horizon/README.md) can proceed once authentication and annotation files are verified. Integrate verified results before finalizing the paper and packages.

## 1. Scope and research

- [x] Read the submitted abstract and preserve its title, authors, host graph, sign-in and network-flow inputs, risk scores, alerts, explanations and path metrics.
- [x] Review prior research on temporal graph detection, login paths and evaluation bias. [Literature](research/atlas_review/literature.md) · [Dataset review](research/atlas_review/datasets.md) · [Validity checks](research/atlas_review/validity.md)
- [x] Separate event labels, documented routes, exact simulated event sequences and benign transaction receipts. Each measures a different outcome.
- [x] The 12 December checklist records twelve specialist subagents working in batches of up to three.
- [x] Check flow validity filters, tag keys and whitespace handling. The [audit](research/atlas_audit/README.md) records constructed tests of the revised reader and separate checks of the earlier pilot.
- [ ] Resolve remaining [independent manuscript checks](research/atlas_review/manuscript_check.md) and the sensitivity of joint inputs to timestamp ties.

## 2. Results with evidence

- [x] Reproduce six [paired LANL models](research/atlas_joint/README.md) and check prior flow availability. The enriched test contains 250,050 events and 50 tags.
- [x] Compare event retrieval at fixed budgets and test prior-source recurrence. [Event audit](research/atlas_events/README.md) · [Model inventory](research/atlas_lanl/README.md)
- [x] Replay seven selected LANL intervals on 12,550,270 recorded sign-ins. [History restoration](research/atlas_stream/README.md)
- [x] Test which prior events change scores and isolate the effect of message ages. [Retention](research/atlas_retention/README.md)
- [x] Compare TGN, GRU, XGBoost and GraphSAGE on four withheld simulated families. [Family results](research/atlas_families/README.md) · [Static baseline](research/atlas_static/README.md)
- [x] Withhold entire authentication and logon-type combinations and control for training volume. [84 new fits](research/atlas_novelty/README.md)
- [x] Test identity sensitivity and rank paths with all families present. [Account changes](research/atlas_stress/README.md) · [Mixed queues](research/atlas_decoder/README.md)
- [x] Repeat the path experiment on 100 fresh simulated timelines (50 each for v1 and v2), each with a paired sparse version. [Four comparison groups](research/atlas_replication/README.md)
- [x] Check authorization lookalikes with fixed rankings. Verify [1,200 conditional distributions and 200 bounds](research/atlas_exchange/README.md) across 100 simulated futures.
- [x] Investigate and document [TGN initialization and frozen-memory replay differences](research/atlas_lineage/README.md). Exact numerical reproduction remains unresolved: all six [fresh refits](research/atlas_novelty/results/stability.csv) differ from their archived parameter hashes.
- [x] Score Synthetic Enterprise, RBA and the earlier Unraveled sample. [Transfer](research/atlas_public/README.md) · [History checks](research/atlas_external_history/README.md)
- [x] Recover all 14 Unraveled authentication exports and verify the original ten-file results. [3,448 eligible sign-ins](research/atlas_unraveled/README.md)
- [x] Check what the PicoDomain sensors recorded and keep benign service linkage separate. [PicoDomain](research/atlas_route/README.md) · [Service receipts](research/tracepoint_atlas/README.md)

## 3. Continuous enterprise evaluation

**Input blocker.** `data/raw/lanl/` is empty. The [earlier download receipt](data/raw/download_receipt.json) records sizes and SHA-256 values matching the [expected hashes](research/atlas_continuous/census.py). Both studies need `redteam.txt.gz` and `auth.txt.gz`; the joint evaluation also needs `flows.txt.gz`. Restore and recheck all three for the full plan. The local [prepared sample](research/atlas_lanl/receipt.json) is Git-ignored and contains only selected records.

**Partial evidence.** The [pilot audit](research/atlas_audit/README.md) covers 432,196 sign-ins. The [six-fit comparison](research/atlas_continuous/parity.json) uses sampled inputs. Full 30-day and 58-day result ledgers are absent.

- [x] Freeze the [30-day evaluation design](research/atlas_continuous/PROTOCOL.md) before scoring the uninterrupted stream. This is a local design record.
- [x] Earlier checks covered the annotation archive, pilot history, flow joins and reproduction of all six fits on sampled inputs. Recheck `redteam.txt.gz` when restored.
- [ ] Download and verify the complete authentication archive against its earlier SHA-256.
- [ ] Download and verify the complete network-flow archive against its earlier SHA-256.
- [ ] Count all eligible events, verify the day splits (0–13 training, 14–20 validation, 21–29 test) and audit the one annotation key matching two logins.
- [ ] Fit the models with complete histories, replay the test interval and compare all 15 scorers. Check daily ranks, threshold ties, delay, false-positive rate and workload.
- [ ] Check how much reversing the final ordering of otherwise tied records changes input flow summaries, ranks and decisions with complete histories. [Tie-order design](research/atlas_audit/TIE_DESIGN.md)
- [ ] Compare both orders of restoring history and expanding the evaluation queue. [Factorial design](research/atlas_factorial/DESIGN.md)
- [ ] Quantify sampling bias with scores held fixed. [Competition design](research/atlas_competition/DESIGN.md)
- [ ] Compare blind and tag-retaining histories at the same sample size with 12 paired schedules and 72 refits. [Write selection](research/atlas_writes/PROTOCOL.md)
- [ ] Evaluate the new weights on each external dataset without tuning on that dataset. The [18 transfer checks](research/atlas_new_transfer/README.md) cover only the original fits. [Transfer design](research/atlas_new_transfer/design.json)
- [ ] Verify [all 58 days](research/atlas_horizon/README.md) of the public authentication release independently, including the 28 days beyond the main design.
- [x] Verify the [pre-campaign pipeline](research/atlas_precampaign/README.md) on 4,138 independent histories and every nonconstant binary assignment to a six-event ranking with ties.
- [ ] Fit the [pre-campaign detector](research/atlas_precampaign/DESIGN.md) without incident labels, calibrate before hour 41 and evaluate all subsequent remote logins.
- [ ] Verify [compressed result ledgers](research/atlas_continuous/verify.py) and document exactly how to rerun each analysis.

## 4. Working software

- [x] Build an offline interface with an interactive timeline, step-level explanations, a review queue, model controls, local log input and JSON export. [Launch](Start-Atlas.cmd)
- [x] Test [266 LANL examples](demo/atlas/check-temporal.mjs) and [1,800 history interventions](demo/atlas/check-recurrence.mjs) against the recorded model calculations.
- [x] Let reviewers open individual simulated timelines and inspect gains and failures. Verify [3,000 complete rankings and 6,000 review budgets](demo/atlas/check-futures.mjs) and [7,200 path decisions](demo/atlas/check-comparison.mjs) in the comparison controls.
- [x] Show the full Unraveled source audit. Verify navigation and interactions on two desktop sizes and two phone sizes.
- [x] Cross-check the [Python batch scorer](research/atlas_cli/README.md) against 266 archived decisions, 2,648 path positions and independent browser calculations. [Example report](research/atlas_cli/example/review.md)
- [ ] Verify the continuous model in the browser and CLI and include the scorer in the offline review archive. The CLI option exists; `research/atlas_continuous/results/examples.json` is missing.
- [ ] Add continuous history, calibration, ranking and sampled-write comparisons to the prototype.
- [ ] Complete final keyboard, phone, tablet and desktop checks. Preserve representative screenshots and results.
- [ ] [Rebuild and test Windows](scripts/package_atlas_windows.py). The [older ZIP](delivery/atlas/Tracepoint-Atlas-Windows.zip) embeds different HTML (SHA-256 prefix `a05e8cbd447a`) from the [standalone viewer](delivery/atlas/Tracepoint-Atlas.html) rebuilt on 30 December (`f128c490aa37`).

## 5. Paper and handoff

**Release inventory.** [Atlas delivery](delivery/atlas/) contains only the standalone HTML and older Windows ZIP. The final `Tracepoint.pdf`, `Tracepoint-LaTeX.zip`, guide (`README.md`), `QA.md`, `Tracepoint-Atlas-Review.zip` and Atlas checksums are absent. [Draft pages](paper/atlas/tmp/) and [CLI examples](research/atlas_cli/example/) are available.

- [x] Create [editable LaTeX](paper/atlas/source/main.tex) with [data-derived tables and vector figures](paper/atlas/source/generated/), references, limitations and a supporting analysis.
- [ ] Revise the introduction, abstract, findings and conclusion after the 30-day checks. Connect every numerical claim to its correct population.
- [ ] Check every PDF page and rebuild the source archive in a clean directory.
- [ ] Include the [demonstration guide](START-HERE.md), examples, final QA record and reproducibility instructions in the release. Add the missing study guides for continuous replay, queue competition, history selection and the factorial comparison before checking the extracted review ZIP.
- [ ] [Package the offline review ZIP](scripts/package_atlas_review.py), verify it after extraction and publish local SHA-256 checksums.
- [ ] Save final links in this file and preserve [earlier project editions](docs/editions.md).

## Decisions for the authors before any submission

- [ ] Confirm the author list, affiliations, corresponding author, contributions, acknowledgments, funding, conflicts, data terms and AI-use disclosure.
- [ ] Choose the journal and adapt the files to its current author instructions. Obtain all authors' approval before submission.

The software is a research prototype. LANL annotations do not establish a linked incident sequence. Exact malicious path recovery is tested in simulation. No journal decision or external submission is claimed.
