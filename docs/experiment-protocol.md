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
2. Fit weights and encoders on training batches only.
3. Reset online state and replay training context.
4. Score validation events chronologically.
5. Select the operational threshold from validation scores for the configured alerts-per-million budget.
6. Save the checkpoint and parameter fingerprint.
7. Score test events chronologically without fitting or threshold changes.
8. Assert the learned parameter fingerprint did not change during test replay.
9. Attach test labels only for metrics.
10. Save scores, alerts, paths, metrics, timing, memory, environment, and hashes.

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

## Multiple seeds and uncertainty

The default research seeds are `42`, `43`, and `44`. Reporting keeps each seed row and calculates:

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
- State that no controlled-scenario result is part of the production paper matrix.

Invalid language:

- “TGN always beats traditional ML.”
- “The system detects zero-day attacks.”
- “LANL contains complete lateral-movement paths or multiple attack families.”
- “Unlabelled events are confirmed benign.”
