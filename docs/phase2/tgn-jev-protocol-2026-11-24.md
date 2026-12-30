# Phase 2 TGNN and typed-triage addendum

Registered on 24 November 2026 before the new training pilot. The original
Phase 2 protocol and its prior results retain their identities.

## TGNN experiment

Use the authentication event projection of the audited flow input. Rebuild
causal authentication features on the same selected event IDs for every arm
and fit vocabulary and scaling using the training partition. Score a complete
timestamp before observing it. Exclude real same-timestamp edges from the
corruption draw. Compare shared negative destinations with (a) reused positive
feature rows and (b) recomputed endpoint and pair features. Only genuine
observations update memory and feature history. Compare the original no-edge
and attention-TGN candidates, GraphSAGE, GRU, Isolation Forest, and rarity under
the same inputs before ranking final candidates. Supervised methods form a
separate group.

The device and data-path pilot uses seed 42, hidden size 32, learning rate
0.001, one epoch, and two arms. Keep the first 3,000 training rows plus their
boundary timestamp, and retain all validation positives plus the first 3,000
validation label-0 rows and their boundary timestamps. Save ordered input IDs,
input hashes, actual counts, and validation results. This small case-control
pilot supports implementation feedback and profiling.

For an expanded comparison, fix the four-setting validation grid and stopping
rule in the existing protocol, and freeze choices before running the five
seeds 42–46. Use AP and recall, precision, and observed false-alert counts at
the validation-frozen 100, 1,000, and 10,000 per million targets. A comparison
on the previously accessed LANL test is retrospective. A paper claim of
confirmed improvement requires an independently sealed and adequately labeled
holdout. None is identified at registration.

## Typed-triage experiment

Pilot a pinned Kev-0.8B checkpoint with a same-input simple classifier, a
head-only update, and an adapter-plus-head update. Freeze questions and
chronological splits prior to labeled evaluation, with optional score-assisted
triage evaluated on the same frozen queue. Require known labels for probability
calibration and count unknowns separately. Report abstention, coverage,
validity, latency, and analyst review load at comparable recall. Fit or tune
only on eligible development examples and preserve all evaluations. A
compatibility or data-readiness pilot has separate provenance from a tuned
model evaluation.

## Runtime

User approved Windows GPU use for new experiments on 24 November. New runs
record the physical GPU, library version, source and data hashes, training
config, and artifact hashes. The historical Kaggle continuation retains its
approved environment and archived source. Local prototype verification uses
frozen weights and fixture authentication records on loopback.
