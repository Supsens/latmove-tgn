# Phase 2 protocol — v1, registered 2026-11-11

Day 1: **11 November 2026**. Execution window ends 8 December 2026.
This protocol precedes new Phase 2 tuning. Historical test results are retrospective.
Dataset and source hashes are binding in each run-set manifest; changing either
creates a new run set, selection directory, and expert cache.

## Data and supervision

- LANL: preserve `lanl-enriched-v3-20261106`, sample seed 20261106. Train
  `[0,14 days)`, validation `[14,21 days)`, retrospective test `[21,30 days)`.
  Background caps: 100000 / 100000 / 250000; preserve all matched positives.
  Recorded counts are 100598 / 100052 / 250050, positives 598 / 52 / 50.
  Revalidate identities and positive coverage in the approved cloud runtime.
- Matched flow comparisons use identical authentication event IDs and only
  completed, previously available flow records. Structural controls remain
  feature-blind. Authentication-only is the initial serving feature set.
- AuthChain: historical generator seeds 20261106 and 20261107, four held-out
  techniques per background (DCOM, PassTheHash, SSH, WMI). Report separately.
- Self-supervised optimization removes attack labels; validation labels select
  hyperparameters/checkpoints. This is **not an entirely label-free pipeline**.
  Supervised XGBoost is a separate supervision group.
- Enrichment changes prevalence. AP and false-alert rates in this sample do not
  estimate production rates. Unmatched events are not guaranteed benign.

## Prespecified comparisons and selection

Primary new mechanism set: `tgn`, `tgn_no_memory`, `tgn_no_time`,
`tgn_no_edge_features` on authentication, seeds **42–46** (20 final runs).
The base TGN is rerun in the same source-versioned set as its ablations.
Historical attention-TGN, GRU, hybrid, exact same-expert mean, structural and
official controls remain separately identified. Canonical synthetic ablations
are contingent on the Week 1 cost decision and must be registered before running.

Four grid points: hidden dimension 32/64 × learning rate .001/.003; seed 42
selection, at most 20 epochs, patience 3. Select highest validation AP; exact
ties prefer smaller hidden dimension then lower learning rate. No test-based
tuning or favorable-seed filtering. Do not introduce more configurations silently.

Primary operating point: validation-selected **1000 alerts/million**, with
explicit inclusive/strict tie semantics. Prespecified sensitivity: 100 and
10000, reported only with validation sample counts and attainable resolution.
Serving selection, before new held-out sessions: among candidates within .01
absolute validation AP of the best, prefer lower measured p95 inference latency,
then lower peak RSS, then fewer parameters. Require auth-only compatibility and
declare whether the 250 ms p95 target is met. Timing must use the same hardware.
This rule does not turn an engineering bundle into the selected final detector.

## New evidence and uncertainty

Development lab sessions and held-out sessions have separate IDs and storage.
Freeze model, feature mapping, prompts (if any), and thresholds **before** collecting
held-out sessions. Target five sessions across multiple days. Split sessions/time
before overlapping windows. Include ordinary logins, failures, benign multi-host
administration, and separately annotated controlled multi-host account use.
Annotations never enter online inference. Unknown labels remain unknown.

Use paired temporal-block and seed summaries for LANL (86400-second blocks),
3600-second synthetic blocks, and session-level lab uncertainty, 2000 bootstrap
replicates. Seeds/events are not independent organizations. The three canonical
TGN contrasts are primary; report all three and multiplicity-aware interpretation.
Other historical/fusion/technique comparisons are exploratory. Report AP,
precision/recall at selected budgets, actual false-alert counts, detection delay,
variability, and path metrics only with actual path truth. An anomaly score is not
a calibrated attack probability. Probability claims require held-out calibration.

## Compute and change control

Optimization, research preprocessing, statistics fitting, calibration, and
training-dependent checks run only on approved Linux cloud runtimes. Local
checks use frozen weights/fixtures and operational normalization only.
USD 100 includes prior spending. Day 1 account-wide usage is USD 79.9224599034
before credits (August–November 11; current period estimated). Attribution,
billing lag, persistent storage and the USD 20 reserve constrain any new run.
No new paid runtime is authorized by a historical price or a credit balance.
Profile a bounded cloud unit before scheduling the remaining set; maintain
independent shutdown, upload deadline, and no automatic replacement.

Protocol revisions must explain the change, timestamp it before new held-out
evaluation, and preserve this version and all prior evidence. Venue selection,
lab availability, source provenance repair, and costed run scheduling remain
Week 1 decisions recorded in `progress.md`.
