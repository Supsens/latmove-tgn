# Experiment Protocol

## Objective

Estimate whether temporal graph state improves ranking of rare red-team authentication events relative to transparent, traditional-ML, sequential, and static-graph baselines, under identical causal data and threshold rules.

## Shared model contract

Every scorer implements:

1. `score_before_observe(batch)`: one finite score in `[0, 1]` per event;
2. `observe(batch)`: update state only after all scores at that timestamp exist;
3. `reset_state()`: clear replay state;
4. `save(checkpoint)`: persist a safe, model-specific checkpoint.

This contract makes the comparison about the representation/model rather than a different evaluation order.

## Leakage-safe execution

For one model, seed, and configured validation alert target:

1. Remove labels from model-facing training, validation, and test batches.
2. Standardise every feature column with the training partition's mean and
   standard deviation, reusing those statistics for validation and test.
   This applies to every scorer in the matrix, so the comparison remains about
   the representation rather than a different preprocessing pipeline. The
   estimated statistics are recorded in the run manifest as `feature_mean`,
   `feature_std`, and `feature_scaling` (LANL `feature_version`
   `causal-case-control-v3`; the AuthChain pipeline already standardises).
3. Fit weights and encoders on training batches only.
4. Reset online state and replay training context.
5. Score validation events chronologically.
6. Select the operational threshold from validation scores for the configured alerts-per-million budget.
7. Save the checkpoint and parameter fingerprint.
8. Score test events chronologically without fitting or threshold changes.
9. Assert the learned parameter fingerprint did not change during test replay.
10. Attach test labels only for metrics.
11. Save scores, alerts, paths, metrics, timing, memory, environment, and hashes.

Test labels are never available to the scorer. Tests also randomize test labels and assert identical scores to detect accidental dependence.

## Baselines and TGNN

### Pair Rarity

A transparent inverse-frequency score for a directed source-destination pair based on earlier events. It establishes whether uncommon pairs alone solve the task.

### Isolation Forest

An unsupervised forest fitted on causal training features. Its raw anomaly output is calibrated without test labels.

### GRU

A gated recurrent event scorer trained with temporal negative samples. It represents sequential state without graph neighbourhood aggregation.

### GraphSAGE

A two-layer PyTorch Geometric GraphSAGE scorer over the accumulated training graph. It tests learned graph neighbourhood information without a TGN-style per-event memory/time module.

### TGN/TGNN

The temporal graph network scores an edge using:

- persistent source and destination memories;
- learnable time encoding;
- authentication edge features;
- recent temporal-neighbour context;
- a link/anomaly scoring head.

Messages and memories update after an equal-time batch is scored. Temporal
negative destinations are limited to nodes visible in prior batches and exclude
self-loops, the current true destination, and every historically observed
directed edge from that source. All edges in the current equal-time batch become
visible to the sampler only after negatives for the whole batch are drawn.

Destination corruption uses a conditional-negative convention: the retained
feature row is the fixed observed event context, and only the candidate
destination supplied to the link decoder changes. The pipeline does not invent
counterfactual authentication feature values. GraphSAGE likewise excludes every
true directed training edge from its static negative pairs.

### Ablations

- `tgn_no_time`: removes explicit time encoding.
- `tgn_no_memory`: removes persistent memory-derived temporal state and, because neighbour context aggregates node memories, memory-derived temporal-neighbour context.
- `tgn_no_edge_features`: removes authentication edge attributes.

The same seeds and protocol are applied to every ablation.

### TGN-Attn (`tgn_attn`)

A frozen Phase 1 variant of the TGN. Only the neighbour aggregation changes:
the unweighted mean pool over recent-neighbour memories is replaced by
multi-head attention. Momentary source and destination memories form an
endpoint query; each head scores neighbours with a scaled dot product between
projected endpoint query and projected neighbour keys, softmax-normalizes the
scores over the neighbour axis, and pools projected neighbour values. `hidden`
splits into `num_heads` slices. All other modules, negatives, seeds, and
protocol are identical to `tgn`; the `tgn` files are not modified.

## Validation alert targets

Configured validation alert targets are operational constraints expressed per one million validation events. Higher targets generally improve recall while increasing false alerts. Threshold-dependent values must always be reported with the configured target.

The paper matrix uses the configured validation alert targets in `configs/paper.yaml`; the score ranking and average precision do not depend on a chosen threshold.

Accordingly, a model/seed combination is fitted and replayed once. Its frozen
validation and test scores are persisted, then each configured budget is
materialized as a separate immutable run with a validation-only threshold,
alerts, paths, and threshold-dependent metrics. This avoids falsely counting
identical retraining work three times and guarantees that budget comparisons use
the same ranking.

## Metrics

Event metrics:

- true/false positives and negatives;
- precision, recall, F1;
- average precision and full precision-recall arrays;
- false alerts per million label-0 (unlabelled) test events; this is the explicit denominator, not a claim that every label-0 event is confirmed benign;
- detection delay in relative seconds.

Resource metrics:

- wall-clock runtime;
- resident-memory change;
- recorded device and environment.

LANL has no complete path truth. The production runner does not invoke
`ScenarioAdapter`, so the generated path table marks truth and path metrics
unavailable rather than reporting numeric zero. Reconstructed LANL alert
sequences are exploratory and unvalidated; they are not measured controlled
results. The scenario adapter, fixture, and metric implementation remain
optional standalone protocol assets for future separately executed work.

## AuthChain held-out-technique protocol (separate experiment)

This is a second, independently executed protocol. It does not modify or
reinterpret the frozen LANL paper matrix above; it is reported in its own
results directory and run root.

### Dataset

AuthChain is generated deterministically by `latmove_tgn.datasets.authchain`
(seed `2026`, `scripts/generate_scenarios.py`). Six known techniques (RDP, SMB,
WinRM, PsExec, ScheduledTask, ServiceInstall) plus benign traffic occupy the
training and validation horizon. Four unseen techniques (WMI, DCOM,
PassTheHash, SSH) are emitted only after the validation horizon. Every attack
scenario is a labelled multi-hop path, so complete path truth exists and
`compute_path_metrics` is exercised with non-empty truth.

### Split

`temporal_leave_one_technique_out` removes the held-out technique and all other
unseen techniques from training and validation, then places the held-out
technique strictly after `validation_end`. Partitions remain strictly
chronological, so the TGN score-before-observe ordering constraint holds.

### Feature scaling

Neural scorers receive per-column standardisation using training-partition
statistics only. Raw causal counts (pair frequency, fan-out, recency in seconds)
reach magnitudes above 100 and drive ReLU edge encoders into a dead state: an
unstandardised TGN emits one constant score for every event and ranks at chance.
Standardisation is a benchmark-protocol choice; validation and test reuse the
training mean and standard deviation and are never used to estimate them.

Since `feature_version: causal-case-control-v3` the same train-only
standardisation is applied to the LANL matrix as well (implementation:
`src/latmove_tgn/features/scaling.py`, shared with the AuthChain pipeline).
Both matrices therefore score every scorer on identical scaled features.

### Pre-registered gate

Recorded before the STAR-TGN model was written. Seeds `42`, `43`, `44`; primary
operating point `50000` alerts per million validation events.

- **G1 (primary):** `star_tgn` mean unseen-technique recall exceeds the strongest
  baseline at the time of the run (currently `tgn`) with non-overlapping
  bootstrap 95% confidence intervals. `gru` and `graphsage` are secondary
  references.
- **G2:** `star_tgn` scenario detection rate and true-edge coverage are not
  lower than the strongest baseline.
- **G3 (mechanism):** `star_tgn` exceeds `star_tgn_no_rps` on mean
  unseen-technique recall.
- **G4 (external validity):** on LANL, `star_tgn` mean AP is not worse than GRU
  beyond the seed confidence interval.

Decision rule: G1 and G3 pass → release AuthChain and the STAR-TGN paper. G1
passes but G3 fails → investigate before claiming the risk-propagation
mechanism. G1 fails → release AuthChain and the protocol as the contribution
and reframe the paper as a benchmark and negative result.

### Pre-registered Phase 0 gate (G0)

Recorded 2026-10-04 while the `causal-case-control-v3` LANL matrix was already
running but before any v3 metric was inspected. Seeds `42`, `43`, `44`;
budgets `10`, `100`, `1000` alerts per million; metric is mean test AP with the
reporting-seed-`2026` bootstrap 95% CI. Reference points from the v2 matrix:
`gru` mean AP `0.1065`, collapsed `tgn` mean AP `0.0912` (constant scores,
dead ReLU).

- **G0a (collapse gone):** standardized `tgn` emits non-constant validation
  scores (more than one unique score) and its mean AP exceeds the v2 collapse
  value `0.0912` with a non-overlapping bootstrap CI.
- **G0b (GRU ballpark):** `tgn` mean AP is within `0.03` absolute of `gru` mean
  AP, or their bootstrap CIs overlap.

Decision rule: G0a and G0b pass → Phase 1 (`tgn_attn`). G0a passes but G0b
fails → proceed to Phase 1 anyway and carry the gap as a reported limitation.
G0a fails → stop: debug the scaling path before writing any new model code.

### Pre-registered Phase 1 gate (G1')

Recorded 2026-10-18, after the `tgn_attn` implementation passed its fixture
smoke (`configs/dev_tgn_attn.yaml`) but before any LANL-scale `tgn_attn` run.
Mechanism: replace the TGN neighbour mean pool with multi-head attention
(`configs/models/tgn_attn.yaml`: `hidden_dim 32`, `epochs 20`, `num_heads 2`,
`neighbor_limit 10`, `learning_rate 0.01` — every other value equals `tgn`).
Protocol: LANL `causal-case-control-v3` matrix, seeds `42/43/44`, budgets
`10/100/1000` alerts per million. Both `tgn` (fresh reference) and `tgn_attn`
train in the identical configuration on the same fleet; per-seed metrics,
per-seed AP spread, and reporting-seed-`2026` bootstrap 95% CIs are computed by
the same `build_results` pipeline as G0. Evidence prior to this recording is
limited to a 4-event fixture smoke; no LANL-scale `tgn_attn` metric has been
inspected.

- **G1a (AP, primary):** `tgn_attn` mean test AP exceeds fresh `tgn` mean test
  AP with non-overlapping bootstrap 95% confidence intervals.
- **G1b (variance, secondary):** `tgn_attn` per-seed AP sample standard
  deviation (`ddof=1`) is below half the fresh `tgn` per-seed AP standard
  deviation. Ground for this criterion: G0 per-seed APs `0.013/0.072/0.364`
  (std ≈ `0.178`); the bound is applied to the freshly measured `tgn` spread,
  not to the G0 value, to stay within one environment.
- **Mechanism attribution:** the only code delta between the two frozen models
  is the attention pool swap in `_neighbour_matrix`; `tgn_no_attention` is
  therefore `tgn` itself, so G1a carries mechanism attribution.

Decision rule: G1a and G1b pass → `tgn_attn` becomes the Phase 2 base. G1a
passes but G1b fails → proceed to Phase 2 with `tgn_attn` as base and the
variance gap reported. G1a fails → `tgn_attn` is archived (no re-tuning inside
Phase 1; `tgn` remains the neural base). Phase 2 proceeds to its own gate in
every arm.

**G1' outcome (evaluated 2026-10-18 from the 18-run G1 matrix
`s3://mlcha-2026-908768512420/latmove/g1/`, all shards `exit=0`).**

| model | mean test AP | per-seed APs | bootstrap 95% CI | per-seed std |
|---|---|---|---|---|
| `tgn` | 0.1496 | 0.0126 / 0.0723 / 0.3640 | [0.0126, 0.3640] | 0.1881 |
| `tgn_attn` | 0.0982 | 0.0428 / 0.1070 / 0.1449 | [0.0428, 0.1449] | 0.0516 |

Budgets 10/100/1000 share one ranking per model (threshold-free AP), so rows
are budget-invariant. The fresh `tgn` reference reproduces the G0 values
exactly, confirming deterministic replay. **G1a: FAIL** — `tgn_attn` mean AP
is 0.0514 lower and the CIs overlap. **G1b: PASS** — variance fell 0.1881 →
0.0516 (3.6× under the 0.5× bound); the attention pool recovered the two weak
seeds (0.0126/0.0723 → 0.0428/0.1070) at the cost of the strong seed
(0.3640 → 0.1449). Verdict per the pre-registered rule: `tgn_attn` is
archived, `tgn` remains the neural base, and Phase 2 proceeds to its own gate.

### Pre-registered Phase 2 gate (G2')

Recorded 2026-10-18, after `star_tgn_v2` passed its fixture smoke
(`configs/dev_star_v2.yaml`) but before any LANL-scale `star_tgn_v2` run.
Mechanism deltas over the frozen `star_tgn` v1: hard negatives (a 50% share of
negative destinations drawn from two-hop plausible-path shapes via
`PlausibleNegativeSampler`, leakage rules identical to the temporal sampler);
GRL-TIM (an auxiliary technique-regression head behind a gradient-reversal
layer on the edge encoder, weight `0.1`, coefficient ramped `0 → 1` across
epochs, replacing neither the main path's stochastic technique masking nor any
other module); and a risk gate (one learned scalar fusing the past-only RPS
taint into the anomaly probability,
`p = 1 - (1 - p_anomaly)(1 - gate * max(source_risk, destination_risk))`,
initialized near zero). Protocol: LANL `causal-case-control-v3`, seeds
`42/43/44`, budgets `10/100/1000`; models `tgn` (Phase 1 winner, fresh
reference), `star_tgn` (v1 baseline, not previously run on LANL),
`star_tgn_v2`, and the three mechanism ablations; all trained in the identical
configuration on one fleet and aggregated by the same `build_results` pipeline
(reporting seed `2026`, 1000 bootstrap samples). Evidence prior to this
recording is limited to the 4-event fixture smoke; no LANL-scale `star_tgn_v2`
metric has been inspected.

- **G2a (AP, primary):** `star_tgn_v2` mean test AP exceeds fresh `tgn` mean
  test AP with non-overlapping bootstrap 95% confidence intervals.
- **G2b (hard-negative mechanism):** `star_tgn_v2` mean test AP exceeds
  `star_tgn_v2_no_hard_negatives` with non-overlapping bootstrap 95% CIs.
- **G2c (stability):** `star_tgn_v2` per-seed AP sample standard deviation
  (`ddof=1`) is below half the fresh `tgn` per-seed AP standard deviation.
- **Reported, not gated:** the GRL-TIM and risk-gate ablations. Both target
  out-of-distribution invariance and operational calibration rather than LANL
  AP; a neutral LANL row is the expected honest outcome. The technique-invariance
  evidence remains the separately executed AuthChain protocol, which is never
  merged into the LANL matrix.

Decision rule: G2a and G2b pass → `star_tgn_v2` becomes the paper neural base.
G2a passes but G2b fails → base with the mechanism caveat reported. G2a fails →
`tgn` remains the paper neural base and Phase 4c proceeds unchanged; no
re-tuning occurs inside Phase 2.

**G2' outcome (evaluated 2026-10-31 from the 54-run G2 matrix
`s3://mlcha-2026-908768512420/latmove/g2/`, all three shards `status=0`).**

| model | mean test AP | per-seed APs (42/43/44) | bootstrap 95% CI | per-seed std |
|---|---|---|---|---|
| `tgn` | 0.1496 | 0.0126 / 0.0723 / 0.3640 | [0.0126, 0.3640] | 0.1881 |
| `star_tgn` | 0.0294 | 0.0224 / 0.0342 / 0.0318 | [0.0224, 0.0342] | 0.0062 |
| `star_tgn_v2` | 0.0491 | 0.0421 / 0.0536 / 0.0516 | [0.0421, 0.0536] | 0.0062 |
| `star_tgn_v2_no_hard_negatives` | 0.0878 | 0.1675 / 0.0364 / 0.0595 | [0.0364, 0.1675] | 0.0699 |
| `star_tgn_v2_no_grl` | 0.0358 | 0.0245 / 0.0199 / 0.0630 | [0.0199, 0.0630] | 0.0237 |
| `star_tgn_v2_no_risk_gate` | 0.0628 | 0.0712 / 0.0510 / 0.0663 | [0.0510, 0.0712] | 0.0105 |

Budgets 10/100/1000 share one ranking per model, so rows are budget-invariant.
The fresh `tgn` reference reproduces the G0/G1 per-seed APs exactly; run IDs
differ only because the G2 fleet bundle omits `.git`, so `git_revision` is
absent from the run digest, not because any configuration or data changed
(`configs/models/tgn.yaml` is byte-identical to the G1 bundle).

**G2a: FAIL** — `star_tgn_v2` mean AP (0.0491) is far below fresh `tgn`
(0.1496), the CIs overlap, and v2 is also below the tgn median seed
(0.0723). **G2b: FAIL** by the pre-registered mean-plus-CI rule (0.0491 vs
0.0878): the ablation's mean is inflated by one seed (0.1675), and
`star_tgn_v2` actually beats the no-hard-negatives variant on two of three
seeds (0.0536 vs 0.0364 and 0.0516 vs 0.0595). The honest reading is that the
hard-negative effect is seed-dependent on this subset, not a reliable win.
**G2c: PASS** — v2 seed variance collapsed to 0.0062 (33× under the fresh tgn
std, every seed inside `[0.042, 0.054]` vs tgn's `[0.013, 0.364]`).

Reported, not gated: GRL-TIM improves mean AP (0.0491 vs 0.0358) on two of
three seeds; the risk gate is slightly negative on two of three seeds (0.0628
without vs 0.0491 with), consistent with its role as a calibration mechanism
rather than an AP mechanism. `star_tgn` v1, never previously run on LANL, is
the weakest neural model (0.0294), so the v2 deltas do not rescue the STAR
family. Verdict per the pre-registered rule: **`tgn` remains the paper neural
base; `star_tgn_v2` is archived as a stability ablation, and Phase 4c proceeds
unchanged with no re-tuning.**

### Known limitations

`rarity` saturates at score `1.0`, so the validation-only threshold selector
returns a strict `1.0` rule and zero alerts at every budget. This is reported as
a property of the transparent baseline, not a coding error.

## Phase 4c final matrix (pre-registered 2026-10-31)

This section was recorded before any Phase 4c run. Phase 4c regenerates the
paper's headline numbers from new immutable artifacts; it does not re-tune any
model and does not revise the G0, G1', or G2' verdicts.

**LANL final matrix.** Seeds `42, 43, 44, 45, 46`; budgets `10, 100, 1000`
alerts per million; models `rarity`, `isolation_forest`, `gru`, `graphsage`,
`tgn`; ablations `tgn_no_time`, `tgn_no_memory`, `tgn_no_edge_features`.
Bootstrap confidence intervals use reporting seed `2026` and `2000` samples
(previous phases used `1000`; Phase 4c uses the Phase 4c row of
`docs/architecture.md`). One seed per fleet shard, written to
`results_final_seed{42..46}` under a new S3 prefix `latmove/4c/`; existing
`results/` and `results_s4*` directories are never overwritten.

**AuthChain final matrix.** Seeds `42, 43, 44, 45, 46`; budgets `10000,
50000, 100000`; models `rarity`, `isolation_forest`, `gru`, `graphsage`,
`tgn`, `star_tgn`, `star_tgn_v2`, `xgboost_scenario`; ablations
`star_tgn_v2_no_hard_negatives`, `star_tgn_v2_no_grl`,
`star_tgn_v2_no_risk_gate`. This supplies the deferred out-of-distribution
evidence for the GRL/risk-gate mechanisms and the missing supervised baseline.
Runs go to a new `artifacts/scenario-runs-final` root and
`results_final_scenario/`; the frozen `results/scenario/` table stays as-is.

**XGBoost scope.** `xgboost_scenario` is scenario-only: the LANL training
period lacks multiple labelled attack families, so the scorer is not entered
in the LANL matrix. It is fitted only on the known-technique training split;
validation and test labels are never passed to any scorer. To support this,
`execute_protocol` passes labelled training batches only to scorers that
declare `uses_labels = True`; every other scorer still receives label-zeroed
batches exactly as before. This is the only evaluator change in Phase 4c and
it predates every Phase 4c run.

**Exploratory fusion and calibration (not gated).** Isotonic calibration is
fitted on validation labels only, applied per model, then combined with mean
late fusion; thresholds are re-selected on the fused validation scores at the
`50000`-per-million budget. Reliability curves are reported for raw versus
calibrated scores. These analyses are exploratory: they are reported with
regenerated artifacts and never promoted to a gate or a causal claim.

**Decision rule.** Manuscript tables and claims are regenerated only from the
Phase 4c artifacts. No model, hyper-parameter, or protocol change may be made
after this pre-registration in response to Phase 4c results.

**Phase 4c outcome (evaluated 2026-11-01).** All five fleet shards completed
(`status=0 sync=0`). The main matrix produced 120 LANL result rows (8 variants
x 5 seeds x 3 budgets = 40 cells) and 660 AuthChain rows (11 variants x 5 seeds
x 4 held-out techniques x 3 budgets = 220 cells). A supplementary, post-main
matrix added the deferred v1 ablations (80 rows: 4 variants x 5 seeds x 4
techniques at 50k), the AuthChain v2 rerun (100 rows: 5 variants x 5 seeds x 4
techniques at 50k), and LANL `star_tgn` seeds 45-46 (6 rows), for 840 scenario
rows and 126 LANL rows total. The supplement exists only to complete the
pre-registered tables; no model, hyper-parameter, or gate definition changed
after the main matrix. Artifacts are under
`results_final_matrix/{lanl,scenario}/`, with raw runs in
`s3://mlcha-2026-908768512420/latmove/4c/` and `.../4c/supp/`.

Five-seed gate re-evaluation at the 50k operating point (pooled v1+v2, the
original gate input): G1 fail (STAR-TGN unseen recall 0.0283 [0.0192, 0.0375]
vs TGN 0.0317 [0.0225, 0.0408]); G2 fail (SDR 0.0283 vs 0.0317, TEC 0.0137 vs
0.0174); G3 pass (STAR-TGN 0.0283 vs `star_tgn_no_rps` 0.0067, v1 only); G4
fail (LANL STAR-TGN 0.0543 [0.0353, 0.0710] vs GRU 0.1458, row-level CI
[0.1305, 0.1617], seed-level CI [0.1197, 0.1723]). The original three-seed
verdicts (G1 fail, G2 fail, G3 pass, G4 fail) are therefore unchanged.

Headline five-seed results (v1, 50k, 20 cells per model; mean [bootstrap 95%
CI]): TGN AP 0.3635 [0.3314, 0.3943], recall 0.0333; GRU AP 0.3625 [0.3496,
0.3752], recall 0.0483; `xgboost_scenario` AP 0.3023 [0.2429, 0.3611], recall
0.0500; STAR-TGN AP 0.2789 [0.2703, 0.2880], recall 0.0250; `star_tgn_v2` AP
0.2878 [0.2770, 0.2989], recall 0.0233; GraphSAGE AP 0.1473, recall 0.0517;
IsolationForest AP 0.1516, recall 0.0100; Rarity AP 0.2044, recall 0.0000. On
AuthChain v2: XGBoost AP 0.2295, GRU 0.2143, TGN 0.2111, STAR-TGN 0.1589,
Rarity 0.1450. On LANL: GRU 0.1458 [0.1197, 0.1723], TGN 0.1009 [0.0211,
0.2354], `tgn_no_edge_features` 0.1039 [0.0909, 0.1162], STAR-TGN 0.0543
[0.0353, 0.0710]. TGN thresholded recall is seed-fragile (0.0000 at seed 46 to
0.0750 at seed 45), while GRU stays in 0.0333-0.0583. XGBoost is deterministic
(subsampling disabled), so its per-seed rows are identical by construction.

Exploratory TGN+GRU fusion (20 cells per rule): raw mean AP 0.3934 [0.3773,
0.4096], unseen recall 0.0500 (overall recall 0.1283), overall F1 0.2018, ECE
0.1228; isotonic-calibrated mean AP 0.4015 [0.3877, 0.4155], unseen recall
0.0150 (overall recall 0.0794), overall F1 0.1367, ECE 0.0631. The raw fusion
AP interval sits just above GRU's and overlaps TGN's; isotonic calibration
halves ECE but lowers thresholded recall, so neither fusion variant is
promoted beyond the exploratory label.

**Deviations and reporting notes.**
- XGBoost subsampling/column subsampling are disabled: XGBoost 3.2 produced
  all-stump trees with the initial 0.9/0.9 settings on the small scenario
  training split. The recorded defaults (`n_estimators=200`, `max_depth=4`,
  `learning_rate=0.1`) were fixed before the main matrix.
- The main seed-46 shard ran on a spot instance and finished before
  interruption; the supplementary seed-46 work ran on on-demand capacity.
- The LANL STAR supplement was aggregated directly from each run's
  `event_metrics.json` because `build_results.py` requires at least one
  primary model in a run set; this is a reporting-validator constraint, not a
  data failure. The main five-seed LANL packages validated normally.
- `check_scenario_gates.py` gained explicit `--budget` and `--lanl-star-ap`
  options (defaults preserve the old behavior); the 5-seed re-evaluation uses
  `--budget 50000`.
- The earlier manuscript table pooled v1 and v2 rows unevenly across models
  (24 cells for four models, 12 for the rest). The final tables report v1 and
  v2 separately; this correction changes no verdict.
- LANL gate CIs bootstrap result rows (budgets are repeated evaluations of the
  same model), so the manuscript reports seed-level CIs over five seed means.
  Both intervals support the same G4 verdict.

## Multiple seeds and uncertainty

The default research seeds are `42`, `43`, and `44` for the original gates;
Phase 4c extends every final table to `42`-`46`. Reporting keeps each seed row
and calculates:

- arithmetic mean;
- sample standard deviation (`ddof=1` when more than one seed);
- minimum and maximum;
- deterministic bootstrap 95% confidence interval using reporting seed `2026`.

No seed may be discarded because it weakens the desired conclusion.

## Suspicious-path construction

Only thresholded alert edges are candidates. A valid path must be:

- directed (`current.destination == next.source`);
- strictly increasing in time;
- within the configured maximum inter-hop gap;
- cycle-safe;
- between configured minimum and maximum hop counts;
- maximal under the builder's deterministic beam policy.

The UI displays exact ordered event IDs and never draws an inferred hop that is absent from `paths.json`.

## Immutable run identity

Run IDs incorporate model, seed, budget, and configuration/dataset fingerprints. If the same complete run already exists, it is hash-validated and reused. An incomplete or modified existing run fails rather than being silently overwritten.

## Valid claims

Preferred language:

- State that TGN achieved higher or lower mean AP than a named baseline on the configured LANL subset only when the generated table supports it.
- State that a difference was inconclusive when seed intervals or spread overlap materially.
- State that reconstructed LANL alert sequences are exploratory because LANL has no complete path truth.
- State that controlled-scenario results come from the separate AuthChain protocol and are never merged into the production LANL matrix.

Invalid language:

- “TGN always beats traditional ML.”
- “The system detects zero-day attacks.”
- “LANL contains complete lateral-movement paths or multiple attack families.”
- “Unlabelled events are confirmed benign.”
