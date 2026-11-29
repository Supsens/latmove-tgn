# Temporal GNN, Jev-Style Triage, and Local Prototype Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task by task. Steps use checkbox syntax for tracking.

**Goal:** Test whether a stronger temporal graph model improves defensive authentication-event detection and deliver a working Windows prototype and reproducible paper package.

**Architecture:** Finish the current flow experiment and use the same causal replay interface for a matched authentication-only comparison. Improve the TGNN first. Benchmark a Jev-style typed classifier as both a standalone baseline and a second-stage alert triage model. Train in Kaggle and Colab and run frozen inference locally.

**Tech stack:** PyTorch, the existing Python and Parquet pipeline, Kaggle, Google Colab, FastAPI, Next.js, PowerShell, and the existing LaTeX manuscript.

**Spec:** [Registered Phase 2 protocol](../../phase2/research-protocol.md), [runtime amendment](../../phase2/runtime-amendment-2026-11-15.md), [original Jev decision](../../../phase2_astra_plan_2026-11-11.md#6-jev-and-qwen3-06b-side-experiment), and the user's 24 November request for both hosted providers, a Jev-style model, and a local prototype. The new experiment and local inference scope will be dated in an addendum during execution.

## Starting point

- The 24 November handoff records 17 of 55 focused flow runs and 13 of 35 core runs audited. All 11 seed-42 methods are available. Seed-43 and seed-44 continuations were active when the handoff was written. Check provider status before assigning more work. [Notebook handoff](../../phase2/online-only-handoff.md)
- The learned hybrid's AP was 0.023353 versus 0.022882 for the exact expert mean on seed 42. Its paired AP difference reversed at seed 43, approximately −0.001696. Supervised XGBoost reached 0.631668 AP on seed 42 in a separate supervision group. [Seed-42 table](../../../paper/phase2/flow-comparison.tex) and [seed-43 audit summary](../../phase2/online-only-handoff.md)
- The registered authentication-only TGN study already has 20 audited runs over seeds 42–46. The no-edge-features ablation had the highest observed mean AP, 0.018521, versus 0.001404 for base TGN. Its family-wise interval for the gain over base includes zero. Reuse these results with their existing provenance. [Canonical results](../../../paper/phase2/canonical-results.tex)
- The current paper is a five-page staged draft. The existing serving path supports frozen authentication-only TGN bundles with an authenticated API, replay dashboard, and journal recovery. Verify the actual export contents before choosing a checkpoint for the local demo. [Current manuscript](../../../paper/phase2/README.md) and [serving guide](../../phase2/live-integration.md)

## Research choices and constraints

- The earlier plan identifies **TypeSafe AI's Jev**, which returns typed decisions. Pilot the openly released **Kev-0.8B** adapter and decision head on its documented Qwen3.5-0.8B base. Keep the earlier planned Qwen3-0.6B classifier as a fallback if Kev cannot complete the compatibility pilot. Any TypeSafe API comparison depends on authorized access and sanitized, approved data. [TypeSafe models](https://docs.typesafe.ai/models) and [Kev model card](https://huggingface.co/jaredpalmer/kev-0.8b)
- Prioritize attention-TGN, the TGN no-edge-features ablation, and one focused correction to the base TGN training inputs. Keep the original base TGN, GRU, GraphSAGE, Isolation Forest, and rarity as controls on matched data. Report learned fusion and the exact expert mean together in the flow study. Group supervised XGBoost and supervised typed models by label access.
- Keep existing sources, results, and protocol hashes intact. Train, preprocess for research, select checkpoints, calibrate thresholds, and build paper results in approved hosted notebooks. The latest request authorizes local frozen inference and prototype verification. Use existing free compute access. A new paid service or subscription requires approval.
- Use identical event IDs, time ranges, feature availability, and evaluation weights within a comparison. Fit scaling, vocabularies, and JEPA target statistics on training only. Keep the full trajectory for any single seed on one runner at a time. Record feature-channel and supervision differences explicitly.
- Treat the known LANL test results as retrospective. Before execution, document a single fresh evaluation source with authorized access, timestamped authentication edges, and reliable event annotation. Use a new held-out period only if provenance establishes that it was untouched and has usable positive coverage. Otherwise use independent authorized recorded telemetry. If neither is available, publish the LANL study as retrospective and mark independent efficacy as pending.
- Use AP as the ranking endpoint. Keep the registered validation target of 1,000 alerts per million with 100 and 10,000 as sensitivity points and report achievable count resolution. Report test recall, precision, the raw false-alert count, and the rate per million label-0 events. Keep test thresholds frozen. Report delay with its coverage and label unknown rows according to the source contract.

## Review focus

- A provider reports completion after a partial experiment. Require an audited run receipt and the exact completed run inventory.
- A checkpoint comes from a different source, dataset, model configuration, or dependency environment. Check identities before loading or continuing it.
- A future or same-timestamp event influences an earlier score. Test prefix invariance and equal-timestamp score-before-observe behavior.
- A fresh evaluation has zero positives or too few independent positive-bearing blocks or sessions. Report coverage and mark superiority inference unavailable where it is unsupported.
- A bundle is incomplete or scored twice after restart. Verify readiness failure on missing or changed weights and exactly-once output parity on a recorded fixture.
- The typed classifier is uncertain, returns an invalid result, or times out. Verify explicit abstention or unavailability and continued TGNN alert delivery.

## 1. Recover and finish the existing flow comparison

**Files:** `docs/phase2/online-only-handoff.md`, `scripts/prepare_portable_notebook.py`, `scripts/package_flow_branches.py`, `cloud/phase2/flow_continue.py`, `cloud/phase2/flow_sync.py`, and `notebooks/colab_flow_resume.ipynb`. Use the existing private input release and frozen seed-42 selections.

- [ ] Query Kaggle status for the existing seed-43 and seed-44 kernels. Pick up each completed commit pointer and its exact opaque archive. Use `scripts/collect_portable_receipt.py --download <new-download-dir> --output <new-evidence-dir>` to check the returned snapshot. Audit source, frozen selections and expected run IDs. Give new private Dataset pointers lineage-specific names and verify their bytes after upload.
- [ ] Give Kaggle the remaining continuation work on its existing branches. Give Colab a distinct seed-45 or seed-46 branch after a small readback and restart pilot. Maintain one active owner per model, seed, data identity, and stage. Start with the existing two-job concurrency budget until the observed quota and export times justify a change.
- [ ] Use the prepared Colab notebook at `artifacts/portable/flow-20261115-v3/colab/colab_flow_resume.ipynb` in verification mode first. Check the input checksum, private Drive write and readback, and checkpoint restore in a fresh runtime. Wire the same three frozen-selection checks already enforced by the Kaggle packager before running seeds 43–46 in Colab. Use the original compatible CPU environment for historical continuation. Check CUDA separately for new model work.
- [ ] Finish the 35-run five-seed core before using quota for optional controls. Export verified partial evidence before notebook time limits. Plan the remaining GPU hours from one measured unit and the available notebook quota.
- [ ] Regenerate reports from the merged, audited inventory. Include per-model completion counts, all available paired seeds, and an explicit missing-run list. Evaluate any claimed flow benefit on an authentication-only projection of the same event IDs and split.

## 2. Improve the TGNN and freeze the main comparison

**Files:** `docs/phase2/tgn-jev-protocol-2026-11-24.md`, `src/latmove_tgn/models/tgn.py`, `src/latmove_tgn/models/tgn_attn.py`, `src/latmove_tgn/models/base.py`, `src/latmove_tgn/features/causal_features.py`, and `cloud/phase2/run_matrix.py`. Add `configs/paper_tgn_jev.yaml` for the new run set.

- [ ] Write and timestamp the addendum before tuning. Freeze matched dataset identities, temporal split rules, model roster, search budget, metrics, and comparisons. Label the existing LANL test retrospective.
- [ ] Confirm the negative-feature mismatch with a fixture containing two destinations with distinct prior degrees or pair counts. The base link objective currently changes destination memory while retaining the positive pair's feature row. For one new candidate, recompute destination-dependent history features from the frozen pre-timestamp state for both branches and verify that a corrupted training pair leaves replay state unchanged. Keep shared metadata and sampling policy fixed. Compare against the original base TGN and existing no-edge ablation.
- [ ] Screen the corrected graph candidate, attention-TGN, and TGN without edge features using seed 42 and validation AP. Give comparable neural controls the registered four settings of hidden dimension 32/64 and learning rate 0.001/0.003, at most 20 epochs and patience 3. Reuse prior trials only when identities and selection rules match. Fix the overall search budget before running it. Use the canonical ablations to describe memory, time encoding, and edge features. The existing no-edge ablation changes both memory messages and the score readout, so interpret it as a joint change.
- [ ] Run one bounded Colab GPU profiling unit using the target backbone. Measure throughput, elapsed time, and restore behavior. Freeze candidate and control hyperparameters using validation and generate seeds 42–46 on disjoint hosted shards. Test prefix invariance, equal-timestamp behavior, reset behavior, and parity for any changed trainer. Save provider/device/dependencies, source/data/config hashes, seed, cursor, checkpoint hash and completion marker.

## 3. Train and evaluate the Jev-style typed model

**Planned files:** `src/latmove_tgn/triage/contracts.py`, `src/latmove_tgn/triage/context.py`, `cloud/phase2/train_typed_triage.py`, `tests/unit/triage/test_contracts.py`, and a Colab notebook generated from the existing portable packaging flow.

- [ ] Define `build_context(event_id: str, event_time: int, available_events: Sequence[AuthEvent]) -> TriageContext` using the repository's authentication event representation. Split by time/session before building windows. Limit context to earlier events plus metadata for the current event that is available at scoring time. Exclude labels, scenario names, absolute host identifiers where unnecessary, and post-event analyst actions from inputs. Use the same bounded context for all typed-model controls. Verify by changing a future row and checking identical earlier context.
- [ ] Define a validated `TriageDecision` contract with finite probability in [0, 1] when available, ordered severity, an abstain/unavailable status, and references to input evidence. Derive probability from the classifier head and evidence references from supplied records. Include an abstention threshold and original event ID. Reject unsupported enum values, invalid probabilities, and evidence references outside the input. The main scorer keeps emitting alerts if triage fails.
- [ ] Pin the Kev adapter, decision head, base model, tokenizer, and training code revisions. On Colab, compare a simple classifier on the same context, the released Kev checkpoint, a head-only update, and a bounded adapter-plus-head fine-tune. Use up to two adapter configurations for one to two epochs after the data and GPU pilot passes. Fit using defensible labeled development examples. Count positives, negatives, and unknowns before choosing a training set. Where labels support calibration, fit it on a separate development slice. If Kev fails the compatibility pilot, record the failure and use the same design with the pinned Qwen3-0.6B classifier.
- [ ] Test the typed model in two roles. For independent event ranking, omit TGNN scores from the context and use the same full evaluation stream, or clearly disclose and limit conclusions to a sampled evaluation. For assisted triage, compare the same frozen TGNN queue with and without the typed classifier. Measure detection AP and low-budget recall where applicable, alert review load at comparable recall, abstention/coverage, calibration on adequately labeled data, schema validity, and latency. Keep an ordinal severity level separate from a probability estimate.
- [ ] If TypeSafe access is available within the authorized budget and the data are approved for that service, run a small, fixed comparison with the same questions on sanitized records. Record model version, availability, errors, usage, and latency.

## 4. Evaluate and write the paper from the actual results

**Files:** `src/latmove_tgn/evaluation/paired_v3.py`, the existing reporting modules, and `paper/phase2/`. Produce `results_tgn_jev_study/` with locked configs and manifests, predictions or their hashes, per-seed metrics, paired intervals, tables, figures, and an inventory. This sibling directory keeps the legacy `results/` manifest inventory separate.

- [ ] Reject mixed event IDs, source revisions, or unmatched seeds. Keep run-set identity and feature view in every row. Generate comparisons from saved scores and retain controls' unfavorable results.
- [ ] On the fresh evaluation, report the predeclared AP contrasts: validation-selected TGNN versus base TGN, and validation-selected TGNN versus the strongest equally supervised non-temporal-graph control, selected on validation from GRU, GraphSAGE and classical controls. Show all controls in the table. Separately compare fine-tuned Kev with its released and head-only checkpoints and assess queue triage against the frozen TGNN alone. Use 2,000 paired replicates over shared chronological blocks and seeds or shared independent sessions, as applicable. Report 95% intervals with multiplicity adjustment, contributing block/session counts, and discarded no-positive replicates. Treat multiple seeds on one stream as training variability.
- [ ] Claim a TGNN ranking win only where the adjusted paired interval is above zero for the relevant frozen comparison. Report an operational win only where recall improves without increasing observed false alerts at the registered validation-calibrated operating point. If the endpoints disagree, report the trade-off explicitly.
- [ ] Make TGNN plus typed triage the main paper contribution only if the tuned head improves over its matched controls and the two-stage system shows a reproducible held-out review-load, recall, or calibration benefit. Otherwise frame the paper around supported TGNN ablations, flow trade-offs, and the prototype. Report the full typed-model comparison either way.
- [ ] Build the updated LaTeX and PDF in a hosted notebook. Verify source and figure provenance, references, page rendering, and table consistency. Keep retrospective results, independent efficacy evidence, and prototype performance distinguishable in the paper.

## 5. Ship and verify the local Windows prototype

**Files:** `cloud/phase2/export_bundle.py`, `src/latmove_tgn/api/live_app.py`, `dashboard/app/live/`, `start_app.ps1`, `stop_app.ps1`, and `README.md`. Add `start_research_demo.ps1` only if the existing launcher cannot start the frozen `/live` workflow cleanly.

- [ ] Reassemble the existing trained auth-only engineering bundle from `docs/phase2/evidence/session-01/trained-bundle/` and `.build/phase2-evidence/tgn-s42-model.pt`. Verify that `bundle.json`, `model.pt`, and the receipt match. Deliver this path in parallel with training. The current loader accepts base TGN and three canonical auth-only ablations. A selected candidate outside that set needs an explicitly versioned exporter/loader change and fixture parity before promotion. Enable optional typed triage in the demo only after its latency and failure-isolation checks pass.
- [ ] Start on loopback and verify health, recorded authentication-event ingest, alert output, dashboard evidence, and journal restart on Windows. Use recorded or benign fixture telemetry for the demo. Check score parity with the hosted fixture under a documented CPU tolerance, exact alert and event IDs, missing-weight failure, and no duplicate alerts on replay.
- [ ] Measure p95 scoring and receive-to-dashboard latency separately on the target laptop for the same workload. Report the protocol's 250 ms scoring target and the prototype plan's 5 s receive-to-dashboard target with actual results. Exercise clean start and shutdown. Confirm the demo works from local artifacts and document the exact startup and regeneration commands.
- [ ] Hand off the verified local bundle, the generated results folder, and the updated paper and README. The demo and research report each identify the checkpoint, run set, and dataset they use.

## Execution order

Start the Kaggle inventory check, Colab restore pilot, and trained Windows smoke test in parallel. The protocol addendum can be drafted while those checks run. The model pilot then determines the schedule for the five-seed benchmark. Assemble the paper as verified shards arrive and add the final claims after the locked comparisons are complete. Publish partial coverage explicitly if hosted quota or fresh-label availability limits the final evidence.

## Primary references

- Temporal graph memory and message passing. [Rossi et al., *Temporal Graph Networks*](https://arxiv.org/abs/2006.10637)
- Structured-decision reference and the checkpoint for the fine-tuning arm. [TypeSafe Jev release](https://typesafe.ai/blog/introducing-system-one-models-and-jev), [Kev model card](https://huggingface.co/jaredpalmer/kev-0.8b), and [Kev training instructions](https://github.com/jaredpalmer/kev#by-hand)
- Source for LANL scope, anonymization, and label format. [LANL dataset documentation](https://csr.lanl.gov/data/cyber1/)
- Hosted Colab resource and session limits. [Google Colab FAQ](https://research.google.com/colaboratory/faq.html)
