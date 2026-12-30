# Phase 2 Astra Plan - Research Paper and Live Anomaly-Detection Prototype

> **Historical plan.** As of 15 November 2026, use
> [the Kaggle/Colab-only execution plan](phase2_online_only_plan_2026-11-15.md).
> AWS and local model/research compute are excluded by the user's latest
> instruction. This document preserves the original objectives and decisions.

- **Plan date:** 11 November 2026
- **Execution window:** Four weeks from the actual execution start; record Day 1 in the progress log.
- **Status:** Plan prepared. Implementation and experiments below are upcoming work.
- **User decisions:** Deliver a research paper, demonstrate locally, support existing logging systems, and investigate TypeSafe Jev / Qwen3-0.6B within the existing project budget.

## 1. What I will deliver

Two primary deliverables:

1. **A complete research manuscript with reproducible evidence.** The conclusion will follow the experiments: TGN, a simpler TGN ablation, GRU, averaging, or another baseline can win. The paper does not depend on proving that STAR-TGN is superior.
2. **A genuine live prototype.** It will ingest new authentication events, calculate scores using a loaded model, update temporal state, publish alerts and evidence, and survive restarts. It will support both a local demonstration lab and a documented Wazuh integration.

A secondary, time-boxed deliverable:

3. **A structured decision experiment using Jev and, if feasible, Qwen3-0.6B.** Evaluate whether this adds useful anomaly scoring or alert triage beyond the primary detector. Fine-tuning is conditional on suitable data, compute, and results from a cheap baseline experiment.

Priority order: **valid research evidence -> working live prototype -> finished paper -> optional small-model extension.** Paper writing and prototype construction proceed while cloud experiments run.

The four-week target is a submission-ready manuscript and a measured prototype. Publication acceptance and a particular model ranking are not completion promises.

## 2. Starting point and important corrections

### Existing assets

- Model code: `src/latmove_tgn/models/` includes TGN, attention-TGN, GRU, STAR variants, the hybrid, and baselines.
- Training and evaluation: `cloud/star_v3/run_matrix.py`, `src/latmove_tgn/training/`, and `cloud/star_v3/regenerate_research.py`.
- Paper draft: `paper/star_tgn_hybrid_v3/`.
- Saved evidence viewer: `dashboard/components/HybridLab.tsx` and `src/latmove_tgn/api/hybrid_routes.py`.
- Existing handoff: `docs/implementation/CONTINUATION.md`, `docs/implementation/STAR_TGN_PROGRESS.md`, and `cloud/star_v3/HANDOFF.md`.

### Historical snapshot, not current AWS status

The previous inspection on 7 November recorded:

| Work | Recorded status |
|---|---|
| AuthChain synthetic matrix | 600 completed run markers |
| LANL authentication job `006-train-auth` | 48/75 completed runs; interrupted |
| LANL flow job `007-train-flow` | No saved run results; not started |
| Analysis snapshot | 646 runs, 112 paired comparisons, 9 incomplete pairs |
| Expected original matrix | 750 unique runs; 141 comparisons including the auth-versus-flow hybrid pair |
| Worker / credits | No active worker found in the checked region; USD 118.53 credits reported then |

These values must be refreshed on Day 1. Credits are not the same as remaining project budget. The 750/141 totals describe the original matrix, not additional Phase 2 ablations or a guarantee of scientific validity.

### Gaps this plan addresses

1. **Saved replay is not live neural inference.** `/hybrid` serves saved predictions. The current React demo uses synthetic events and pair-rarity scoring; the separate HTML demo includes simulated scores/latency. The new live view must identify the actual scorer and display measured timing.
2. **An output-directory change is insufficient for reference-model repair.** The current runner shares `/opt/star-v3/results/shared-expert-cache`; its training signatures do not include a source/adapter revision. A new `010-official-fix` output can still reload an old completed expert. Before provenance repair, introduce a source-versioned, isolated cache and verify which weights were trained or resumed. Preserve historical caches.
3. **The canonical TGN ablations are not automatically supported by the v3 runner.** Existing YAML files do not by themselves add `tgn_no_memory`, `tgn_no_time`, or `tgn_no_edge_features` to the runner's hard-coded model mapping. Add and verify explicit support in a versioned Phase 2 run set.
4. **Old test results have already influenced development.** Treat them as retrospective evidence. A new model seed does not create a new independent dataset. Any redesigned model needs a frozen protocol and additional held-out evidence.
5. **LANL-to-live transfer is unproven.** A checkpoint trained on anonymized, sampled LANL events may not work well on Windows or Linux operational logs. Live execution and useful detection are separate things to test.

This plan takes precedence over the old handoff's runtime estimates and repair suggestions where the corrections above apply. The old records remain historical evidence.

## 3. Research direction

### Working paper title

**Temporal Graph Models for Lateral-Movement Detection: Ablations, Operational Trade-offs, and a Streaming Prototype**

Keep the institution's approved project title in official submission documents. Finalize the paper title after the research results and venue scope are clear.

### Research questions

- **RQ1:** Which components actually improve detection: temporal memory, time encoding, edge features, attention, a sequence expert, risk propagation, or completed-flow context?
- **RQ2:** Does the extra complexity improve recall at a practical false-alert budget, or only improve ranking metrics?
- **RQ3:** How much of the offline result survives chronological streaming, unseen hosts, missing fields, and a new collection environment?
- **RQ4, optional:** Can a structured language-model decision layer improve detection or triage at an acceptable latency and cost?

The contribution should be a controlled ablation study plus an evaluated streaming implementation. An architecture novelty claim is appropriate only if a tested new mechanism earns it. If simpler models win, that result and the explanation of unnecessary complexity become part of the paper.

### Model comparison policy

| Group | Candidates / purpose |
|---|---|
| Primary temporal comparison | TGN, attention-TGN, GRU, hybrid, exact same-expert mean |
| Mechanism ablations | TGN without memory, time encoding, or edge features; existing hybrid without sequence, risk, or path context |
| Reference / simpler controls | Pinned official TGN, GraphSAGE, pair rarity, Isolation Forest |
| Historical comparisons | STAR-TGN v1/v2, retained as labeled comparisons |
| Supervised comparison | XGBoost with training labels, reported separately from label-free training objectives |
| Optional text decision comparison | Jev, untuned Qwen3-0.6B, and a small tuned Qwen classifier if justified |

Self-supervised training with label-based validation selection is not an entirely label-free pipeline; state that explicitly. Match data access and supervision when comparing methods.

Choose hyperparameters and a deployment candidate using validation evidence and measured resource requirements, before opening new held-out results. Report all prespecified final comparisons rather than selecting a favorable seed or test subset. If performance is practically tied, prefer the simpler, faster model under a rule recorded before selection.

The best research model and the deployed model can differ if one requires unavailable flow features or cannot meet serving targets. Explain the trade-off and keep their names and results distinct.

## 4. Research execution and evidence rules

### R1 - Recover and audit the existing experiment state

- Inventory S3 jobs, run markers, checkpoints, source bundles, configuration hashes, and expert fingerprints.
- Reconcile the recorded 648 completed markers versus the 646-run analysis snapshot; verify whether the difference is simply the snapshot time.
- Inspect interrupted-job logs and checkpoint compatibility before resuming `006` and `007`.
- Verify the training source and reference adapter used by each official-TGN run. A manifest field alone does not prove fresh training.
- Resume unchanged compatible work with its exact source. Put corrections and new experiments in separate versioned output/cache locations.
- Publish an expected-run inventory with `complete`, `pending`, `interrupted`, `invalid`, and `omitted-with-reason` states.

**Done when:** every existing result selected for the paper has known provenance, every unfinished item has an explicit disposition, and the remaining cloud work has a measured cost estimate.

### R2 - Freeze the Phase 2 protocol before new tuning

Record in `docs/phase2/research-protocol.md`:

- Dataset identities, chronological partitions, feature sets, supervision, model variants, selection rules, seeds 42-46, and compute limits.
- A fixed small hyperparameter budget; reuse the existing four-configuration grid where comparable. Avoid an open-ended architecture search.
- Existing validation-selected operating point of 1,000 alerts/million. Additional budget sensitivity, such as 100 and 10,000, must be declared before evaluation and reported where sample size supports it.
- Separate train, validation/calibration, and held-out session boundaries. Split before constructing overlapping temporal windows.
- Which comparisons are primary and which are exploratory. Use paired temporal-block/seed or session-level uncertainty; do not pretend repeated events or training seeds are independent organizations.

Preserve the original LANL sampling and contamination disclosures. The enriched sample preserves positives and reduces background; its AP and false-alert behavior do not directly estimate performance at deployment prevalence. Unmatched LANL events are not guaranteed clean negatives.

### R3 - Complete useful comparisons and add canonical ablations

1. Finish or explicitly account for the remaining authentication matrix, then flow comparisons, within the measured budget.
2. Implement the three canonical TGN ablations in a versioned runner. Verify that the flags change the mechanism, survive checkpoint loading, and produce distinct run/cache identities.
3. Run five final seeds for the primary authentication ablation comparison. Add matched synthetic technique-specific comparisons within the allocated compute budget.
4. Keep the auth-only versus flow comparison on identical authentication event identities. GraphSAGE and rarity remain structural controls if they do not consume flow attributes.
5. Audit the official reference's use of the host roster and strict-past neighbors. Disclose the offline allocation adaptation rather than describing it as an unrestricted inductive online baseline.
6. Regenerate metrics from predictions, verify hashes, and audit any surprising result or score collapse before interpreting it.

Do not import historical ablation numbers into the new table if their sampling, trainer, or preprocessing differs. Expanded Phase 2 totals come from the expected-run inventory, not the old 750-run target.

### R4 - Obtain genuinely new streaming evidence

- Collect real, authorized authentication activity in the local lab: ordinary logins, failures, administrator fan-out, and a multi-host account-use sequence.
- Keep benign multi-host administration as a control; a chain is not automatically an attack.
- Separate development sessions from held-out sessions collected after the serving model and protocol freeze. Target at least five held-out sessions across multiple days; record any shortfall.
- Store scenario annotations separately from model inputs. Online scoring receives no attack labels, future events, attack names, or scenario IDs.
- Test both frozen transfer and, if feasible, a separately reported cloud-trained lab-domain model. Do not quietly adapt on the held-out live sequence.
- New synthetic backgrounds are useful sensitivity tests, but are still synthetic and do not replace independent real-world evaluation.

If an additional public dataset with compatible host-to-host authentication semantics is practical by Day 3, register it. Otherwise focus on LANL plus the independent lab sessions rather than expanding into unrelated flow-classification benchmarks.

### R5 - Evaluate and write

Primary evidence: AP, recall/precision at validation-selected budgets, observed false alerts, detection delay, and per-seed variability. Report scenario/path metrics only where actual path ground truth exists.

Operational evidence: throughput, backlog, p50/p95/p99 latency, peak RSS, restart behavior, missing-feature rate, and cost. Measure inference separately from replay/export and total training separately from checkpoint reload time.

Probability claims require held-out calibration checks such as Brier score, log loss, and reliability plots, with small-sample and prevalence limitations. A 0-1 anomaly rank is not automatically a probability of attack.

The manuscript will contain methods, related work, protocol, ablations, paired uncertainty, streaming evaluation, limitations, and a reproducibility appendix. Select a suitable venue/template by the end of Week 1 and assess contribution fit by the end of Week 2.

**Paper completion gate:** all cited numbers trace to artifacts; every planned comparison is completed or transparently accounted for; every claimed benefit has appropriate evidence; editable sources, bibliography, figures, tables, and a clean PDF are delivered.

## 5. Live prototype architecture

```text
Local lab / existing endpoints
  Linux SSH authentication logs or Windows Security events
                         |
              Wazuh manager / collector
                         |
       Versioned connector -> authenticated ingestion API
                         |
                  Durable event journal
                         |
        Ordering buffer + duplicate/late-event policy
                         |
       Causal features -> loaded frozen scorer -> state commit
                         |
          Persisted scores, alerts, and evidence paths
                         |                    |
                         |        Optional Jev/Qwen worker
                         |        -> persisted assessments
                         |
       Resumable SSE -> live dashboard + JSON alert export
```

Use FastAPI, the existing Python model interfaces, SQLite for the initial journal/outbox, and the existing Next.js dashboard. A single state-owning worker per environment is sufficient for this prototype. Larger distributed infrastructure is outside the four-week critical path.

### P1 - Define the ingestion and decision contracts

Proposed incoming fields:

- Schema version, environment ID, producer ID, stable external event ID.
- Event time, receive time, timezone/clock provenance, and original timestamp resolution.
- Source host/IP, destination host, user/account, authentication type, outcome, and relevant logon fields.
- Connector version, original event reference, and field-availability indicators.

Ground truth is optional annotation stored outside the inference payload. Unknown labels must not silently become benign labels. The server generates scores; client-provided scores cannot substitute for model execution.

Proposed decision fields:

- Event ID, model name, immutable bundle hash, processing sequence, and state epoch.
- Anomaly score, threshold, alert decision, and threshold semantics.
- Calibration status and optional calibrated probability, distinct from the anomaly score.
- Feature completeness, warm-up status, component scores where available, evidence event IDs, and measured processing latency.

Malformed records and unresolved source/destination identities receive an explicit rejection or unscored status. Do not invent a graph edge to make the UI look complete.

### P2 - Build a deployable inference bundle

Package together:

1. Selected weights and model configuration.
2. Exact feature order, categorical vocabulary, scaling statistics, and unknown-category policy.
3. Threshold/calibration artifacts and their data provenance.
4. Initialization/warm-up policy, compatible feature-state schema, and bundle hashes.

Reuse `score_before_observe`, `observe`, and checkpoint interfaces in `src/latmove_tgn/models/base.py`. Add a serving loader with explicit supported models; fail readiness on incompatible bundles.

Do not restore unrelated LANL host memory into the local lab. Start new environments with an explicit fresh-state policy and visible warm-up. Persist runtime state separately from the immutable weights. A flow-trained bundle cannot silently accept missing flow columns as if it were auth-only.

A newly trained lab-domain bundle, if needed, gets its own identity and evaluation. It is not a renamed LANL result.

### P3 - Implement causal, restartable stream processing

- Normalize event times and buffer bounded out-of-order arrivals; start with a configurable two-second lateness allowance and measure the resulting trade-off.
- Score all events in the same timestamp group from one pre-group state, then commit their feature/model updates once. Preserve original timestamp precision.
- After a group is finalized, quarantine late records for separate handling rather than retroactively changing published scores.
- Deduplicate using environment + producer + stable event ID. Define a separate strategy for sources without native IDs that does not collapse legitimate repeated logins.
- Journal accepted events and persist decisions in an outbox. Recover from a consistent feature/model snapshot plus journal sequence after a crash.
- Bound queues, graph/host history, and retention; document model-consistent eviction or explicit capacity rejection.
- Keep learned weights frozen during live inference. There is no automatic retraining from incoming alerts.

Recovery tests must demonstrate one logical state update per accepted unique event, including crashes between scoring, persistence, and publication. Do not claim a distributed exactly-once guarantee.

Completed-flow support is conditional: use only records whose flows have ended and whose records were available before the authentication decision. Report unavailable coverage explicitly. Start the live service with authentication-only scoring.

### P4 - Support both a local demo and an existing logging system

**Local demo lab:** use isolated local VMs/containers with at least three host identities. Generate real authorized SSH logins, failures, normal multi-host administration, and a controlled multi-host sequence. Show the original log record arriving and a newly calculated model score. Keep a replay mode for repeatability, visibly labeled as replay.

**Primary integration:** Wazuh. Implement a manager-side forwarder for the supported authentication stream, with file rotation handling, durable offsets, retries, and stable IDs. Map Linux SSH/syslog records and Windows Security 4624/4625 records, using the remote source and authenticated-to host rather than the Wazuh manager as the endpoints.

The graph needs normal history, not only upstream alerts. Wazuh's JSON all-event archive is `/var/ossec/logs/archives/archives.json`, enabled by `<logall_json>yes</logall_json>` under its global configuration. It is disabled by default. Scope collection and set retention because archives can grow significantly. Enabling this on an existing installation is an explicit deployment configuration step.

**Portable integration surface:** also document a canonical JSON/HTTP input and JSON alert output, so other collectors can translate to it. Wazuh will be the first implementation-tested connector; Elastic, Splunk, and other systems are not claimed as tested merely because they can send JSON.

By Day 3, establish available local resources and whether an existing Wazuh installation is accessible. If none is available, validate against a standard Wazuh test installation with real endpoint logs and provide an external-installation runbook. Clearly distinguish tested product integration from an unperformed organizational deployment.

The local demo request permits local collection, operational normalization, and inference. Model training, fitting statistics/calibrators, fine-tuning, and research-dataset preprocessing remain on approved cloud runtimes.

### P5 - Add a dedicated live dashboard

Use a new `/live` page with:

- Actual model/bundle identity and a clear live / replay / demonstration label.
- Event feed, anomaly scores, alert thresholds, source/destination graph, and evidence paths from scored events.
- Connector health, receive lag, scoring latency, backlog, dropped/quarantined records, and warm-up status.
- Persistent SSE with heartbeats, event IDs, and `Last-Event-ID` recovery.
- Read-only browser clients: opening two tabs must not reset the scorer or advance the source twice.

Collection and scoring continue when the browser is closed. Unknown-label live streams show operational counters rather than fabricated precision, recall, or F1. Path explanations reference actual evidence; injected scenario labels do not define the detected path.

### P6 - Measure the prototype

Initial acceptance targets, to validate on declared hardware:

| Test | Target / required evidence |
|---|---|
| Genuine inference | A new source event receives a freshly computed score from the named loaded bundle |
| Steady-state load | 10 accepted events/second for 30 minutes with no unexplained loss and no growing backlog |
| Scoring latency | p95 at or below 250 ms under the declared load, after warm-up |
| Receive-to-dashboard delay | p95 at or below 5 seconds including ordering buffer; separately report source-to-receive lag |
| Duplicate delivery | Re-delivery does not produce a second state transition |
| Restart | Recover scores/state from a consistent snapshot and journal within stated numerical tolerance |
| Causality | Equal-time ordering, late events, and future arrivals follow the declared policy |
| Integration | Real lab-to-collector-to-scorer-to-browser evidence plus Wazuh deployment instructions |
| Unseen/missing fields | Explicit, tested behavior for unknown hosts/categories and incomplete records |

These are proposed targets, not existing capabilities. If a candidate misses them, profile it and test a simpler validation-supported scorer. Publish the measured operating range rather than substituting simulated timing.

## 6. Jev and Qwen3-0.6B side experiment

### What the Jev idea means here

The linked TypeSafe release describes Jev as a model for typed decisions rather than general text generation. Its documented primitives include:

- **Noul:** a yes/no probability for a stated question.
- **Score:** a position on descriptive ordered levels, with a level distribution and confidence.
- **Choice:** a choice among fixed alternatives with probabilities.

This is a useful interface for anomaly assessment. Schema correctness does not guarantee the security judgment is correct. A normalized severity score and distribution-based confidence are not automatically calibrated attack probabilities. Measure these properties on our data; do not repeat vendor speed or accuracy claims as our results.

Qwen can be trained to expose a similarly useful typed interface. That does not reproduce Jev's proprietary architecture, parallel sampler, or RLCD training method.

### L1 - Establish a small, fair benchmark

- Use fixed-length, causal authentication-context windows with a bounded input/token budget.
- Separate task variants: text/context-only assessment, and detector-assisted triage that includes the primary model's score. The latter is not an independent replacement-detector baseline.
- Compare with a simple classifier using the same context features, plus the primary detector on matched evaluation events.
- Partition by time/session and, where practical, held-out hosts before making windows. Exclude ground-truth tags, scenario names, filenames that reveal labels, and future information.
- Use verified labels for supervised targets. Teacher opinions or incomplete benchmark negatives are not automatically ground truth.
- If online assessment is restricted to candidate alerts, report conditional triage performance and the end-to-end detector performance separately. Include a representative control sample when assessing whole-stream utility.

### L2 - Evaluate Jev before building a replacement

If access is available, pin the returned model version and ask a small set of atomic questions, such as whether the supplied context supports an unusual authentication chain or an unexplained account/host transition.

Use descriptive severity levels for ordinal scoring and the probability primitive for binary questions. Save the question definitions, input schema, model version, answers, usage, failures, and actual latency. Freeze prompts before held-out evaluation.

Use sanitized lab/public records for the first benchmark. Keep provider failures as `unavailable`, not as zero risk. A timeout must not stall or alter the primary detector's state updates.

### L3 - Test Qwen cheaply, then decide whether to fine-tune

1. Pin `Qwen/Qwen3-0.6B` and its tokenizer revision. Establish an untuned short-output, non-thinking baseline with a strict response schema.
2. Test a frozen Qwen representation with a small supervised classification head. Serialize class probabilities and reason categories in code, avoiding arbitrary generated numeric confidence as the probability source.
3. If the frozen baseline shows useful signal and cloud GPU access is available within budget, run a small LoRA/QLoRA classifier experiment. Start with roughly 2,000-10,000 non-duplicated development windows if adequate labels exist, at most two configurations, and one to two epochs with validation stopping.
4. Fit probability calibration only on a separate validation/calibration split. If training was class-enriched, account for prevalence when interpreting probabilities.
5. Compare untuned, frozen-head, and tuned variants using the same held-out windows. Measure AP, low-budget recall, calibration, latency, memory, and cost. Recheck after quantization if deploying a quantized model.

Any teacher-assisted training uses permitted development data and permitted provider outputs; teacher labels remain distinguishable from independently verified labels. If suitable data, GPU quota, or useful baseline signal is absent, deliver the experiment report and defer fine-tuning.

### L4 - Integration and stop rule

The initial integration is asynchronous side-by-side scoring / triage. Preserve the primary anomaly score and show the optional assessment separately, with evidence IDs, model version, and availability status. Reason codes must be supported by available input fields.

Fusion with the detector is a separate experiment requiring held-out improvement against simple fusion and individual-score controls. Do not bolt together two scores and call the result better.

**Time box:** at most two working days after the core streaming path works. Stop optional development by Day 21. Promote it only if it demonstrates an operational benefit or a credible cost/latency trade-off on held-out evidence. Typed output alone is not a research result.

## 7. Four-week schedule and decision points

| Period | Research / paper work | Prototype / optional work | Exit condition |
|---|---|---|---|
| Days 1-3 | Refresh evidence and spending; audit caches; freeze experiment protocol, model selection, and venue shortlist | Confirm local resources and logging feed; define live schemas and serving bundle | Costed execution backlog, reproducible protocol, chosen integration path |
| Days 4-7 | Resume bounded cloud work; verify reference provenance; implement versioned TGN ablation support; draft related work/methods | Load an actual checkpoint; prove score-before-observe parity; build ingestion journal and Wazuh forwarder skeleton | Verified cloud jobs and one real collected event through the serving boundary |
| Days 8-14 | Complete primary comparisons/ablations; regenerate retrospective tables; decide paper emphasis | Finish ordered scoring, restart recovery, live SSE, and local/Wazuh end-to-end path | Primary model and calibration frozen; functional live vertical slice; main paper outline complete |
| Days 15-21 | Evaluate held-out lab sessions and operating-point behavior; measure system performance; draft results | Test reconnects, late events, duplicates, unknown fields; time-box Jev/Qwen study if core is stable | Frozen result set, measured live behavior, optional experiment kept or deferred |
| Days 22-28 | Finalize tables, figures, limitations, bibliography, and manuscript PDF; review claims and reproduction steps | Polish demo and deployment guide; package versioned bundles and test evidence | Paper and prototype release with reproducible evidence |

### Decision A - End of Week 1

Choose the smallest experiment set that answers the registered research questions within the measured remaining budget. Continue the original matrix where affordable; record justified omissions instead of allowing an unbounded run queue to consume prototype time. Omission rules must be based on budget, invalid provenance, or scope, not unfavorable results.

### Decision B - End of Week 2

- If TGN or an ablation is strongest: center the paper on that model and the mechanisms that matter.
- If averaging/GRU wins: center the paper on the comparative evidence and complexity trade-offs.
- If supervised XGBoost wins: report its training-label advantage and keep the self-supervised conclusion separate.
- If there is no useful detection at the declared operating point: write an honest empirical/systems study, investigate the failure, and target an appropriate venue. Do not imply deployment efficacy from a working UI.

Freeze the deployment candidate using the registered validation rule. Any subsequent substantive model change requires a new version and new held-out evidence; it cannot silently inherit the earlier confirmation claim.

### Decision C - End of Week 3

Freeze model development. Fine-tuning or another connector cannot displace the final paper, real integration tests, or reproducibility package. Remaining bugs and unsupported claims are higher priority than adding a new model family.

## 8. Budget and resource plan

The **existing USD 100 project ceiling includes prior project spending**; this is not a fresh USD 100 allowance. Reconcile actual spending, committed instances/storage, remaining eligible credits, and billing lag on Day 1. Record all bounded session costs in a ledger.

Planning envelopes for the whole project, subject to the money actually remaining:

| Envelope | Upper planning allocation |
|---|---:|
| Core research compute, including prior experiments and repairs | USD 50 |
| Cloud prototype verification and any lab-domain training | USD 15 |
| Optional small-model compute | USD 5 |
| Storage, transfer, and related infrastructure overhead | USD 10 |
| Reserve | USD 20 |
| Total | USD 100 |

This keeps the original USD 70 compute / USD 10 storage-transfer / USD 20 reserve structure. Rebalance only within the actual remaining allowance. Cut optional work first.

Execution controls:

- Recheck price, quota, and usable credits before a paid session. Historical USD 0.357/hour pricing is not a current quote.
- Profile a bounded initial work unit before estimating the rest. Old cached/resumed timings do not justify a confident three- or four-session forecast.
- Retain independent hard runtime limits, checkpoint synchronization, and termination behavior. Do not provision automatic replacements.
- Prefer local live inference and local lab collection to an always-on cloud demo. Use cloud for research preprocessing, training, calibration, and training-dependent tests.
- Existing GPU quota was previously zero. GPU availability is a dependency for optional fine-tuning, not an assumption that justifies spending on a long CPU fine-tune.
- Jev is an external service: AWS credits do not pay TypeSafe fees. Start with available free/trial access; if paid access needs a separate payment source, resolve that before calls. No paid Jev experiment is required to complete the two primary deliverables.
- A cloud session ends with a durable status record, artifact hashes, remaining tasks, and a cost update so another model can continue.

## 9. Planned implementation map

The paths below are proposed additions or extensions, not claims that the functionality already exists. Match the repository's conventions during implementation.

| Area | Planned location / existing extension point |
|---|---|
| Research protocol and progress | `docs/phase2/research-protocol.md`, `docs/phase2/progress.md` |
| Source-aware matrix and ablations | New `cloud/phase2/` runner/configuration; reuse inspected `cloud/star_v3/` logic without silently changing historical jobs |
| Run inventory / analysis | Versioned Phase 2 artifact directory and expected-run manifest; extend regeneration with explicit canonical run selection |
| Live contracts and API | `src/latmove_tgn/api/live_schemas.py`, `live_routes.py`, and a live app entry point |
| Scorer bundle / ordering / persistence | `src/latmove_tgn/streaming/` |
| Collector adapters | `src/latmove_tgn/connectors/`, starting with Wazuh |
| Optional typed assessments | `src/latmove_tgn/decision/` plus isolated Jev/Qwen dependencies |
| Live dashboard | `dashboard/app/live/page.tsx`, `dashboard/components/LiveConsole.tsx`, `dashboard/lib/live.ts` |
| Lab and deployment guide | `demo/live-lab/`, `docs/phase2/live-integration.md` |
| Integration verification | `tests/integration/test_live_ingestion.py`, related frozen-model unit tests, `dashboard/e2e/live.spec.ts` |
| Paper | Preserve `paper/star_tgn_hybrid_v3/`; create `paper/phase2/` for the final model-neutral manuscript |

Read `dashboard/AGENTS.md` before frontend implementation. Preserve the current extensive uncommitted work; use scoped backups and do not reset/clean the checkout. Git commits require an explicit user request.

### Verification strategy

- Use frozen fixtures for local arithmetic, serialization, ordering, bundle compatibility, and inference parity checks.
- Run optimizer/checkpoint-training, dataset preparation, and fitted-calibration checks on the approved cloud runtime.
- Exercise the entire real log -> connector -> ingest -> scoring -> persistence -> browser path, not only mocked endpoint responses.
- Test restart, duplicate delivery, equal timestamps, late arrivals, schema failures, unknown hosts, and multi-client reconnects.
- On connected deployments, validate authentication and environment isolation, escape log text in the UI, and ensure raw log content cannot act as instructions to the optional model.
- Generate scientific tables from immutable evidence. Record code, data, dependency, bundle, and configuration versions alongside measurements.

## 10. Final delivery checklist

### Research paper

- [ ] Complete editable manuscript, bibliography, figures, tables, and compiled PDF.
- [ ] Clearly stated contribution supported by measured results, including negative findings.
- [ ] Five-seed primary comparison and meaningful TGN/component ablations, or explicit justified limitations.
- [ ] Supervised and self-supervised training regimes distinguished.
- [ ] New streaming/session evaluation separated from retrospective LANL and synthetic results.
- [ ] Operating-point behavior, paired uncertainty, domain shift, and sampling limitations reported.
- [ ] Every table row traceable to a verified run and protocol; unresolved provenance is excluded or clearly marked.

### Real-time prototype

- [ ] A trusted model bundle calculates new scores from newly collected events.
- [ ] Local lab demo using real authentication logs.
- [ ] Tested Wazuh integration and an existing-installation deployment runbook.
- [ ] Generic JSON input/output contract with accurately stated compatibility.
- [ ] Ordered causal state, duplicate policy, persistence, and crash recovery.
- [ ] Continuous live view with actual model identity, evidence, and measured timing.
- [ ] Measured throughput/latency and documented failure/late-event behavior.
- [ ] Replay and demonstration modes explicitly distinguished from live inference.

### Optional decision-model study

- [ ] Jev availability and baseline evaluated, or an explicit access-based deferral.
- [ ] Qwen baseline and fine-tuning go/no-go decision recorded.
- [ ] Held-out utility/calibration/cost evidence for any promoted component.
- [ ] No dependency on the optional component for core detector operation.

### Handoff package

- [ ] Versioned release inventory with hashes, environment details, deployment steps, and demo script.
- [ ] Final status/cost ledger and any remaining limitations.
- [ ] Source-preserving package; datasets/weights referenced with their access and license requirements.

## 11. First execution steps after this plan

1. Refresh AWS/S3 state and actual remaining budget; compare against the dated November 7 snapshot.
2. Audit source/cache identity and reference provenance before submitting any repair job.
3. Write the Phase 2 research protocol, expected-run inventory, and week-one task log.
4. Establish the local lab/Wazuh environment and live event schema while bounded cloud work proceeds.
5. Package one real checkpoint and prove inference parity, then build the first end-to-end live path.
6. Continue the weekly decision points above; keep each handoff explicit about completed work versus next actions.

Writing this plan does not itself start cloud jobs, change existing collectors, or implement the proposed components.

## 12. Sources used for planning

Repository evidence:

- `docs/implementation/CONTINUATION.md`
- `docs/implementation/STAR_TGN_PROGRESS.md`
- `cloud/star_v3/HANDOFF.md`
- `cloud/star_v3/run_matrix.py`
- `cloud/star_v3/regenerate_research.py`
- `src/latmove_tgn/training/hybrid_trainer.py`
- `src/latmove_tgn/training/official_trainer_v3.py`
- `src/latmove_tgn/data/protocol_v3.py`
- `src/latmove_tgn/models/base.py`
- `src/latmove_tgn/demo/engine.py`
- `src/latmove_tgn/api/hybrid_routes.py`
- `paper/star_tgn_hybrid_v3/main.tex`

External primary documentation:

- TypeSafe Jev introduction supplied by the user: https://typesafe.ai/blog/introducing-system-one-models-and-jev
- TypeSafe API concepts: https://docs.typesafe.ai/introduction
- Score semantics: https://docs.typesafe.ai/primitives/score.md
- Noul semantics: https://docs.typesafe.ai/primitives/noul.md
- Qwen3-0.6B model card: https://huggingface.co/Qwen/Qwen3-0.6B
- Wazuh all-event logging: https://documentation.wazuh.com/current/user-manual/manager/event-logging.html

Recheck API versions, prices, access conditions, and dependency requirements when implementing. Vendor-reported capability is background information, not a substitute for this project's evaluation.
