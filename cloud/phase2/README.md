# Phase 2 cloud tools

> **Current execution:** hosted Kaggle/Colab only; see
> [the revised plan](../../phase2_online_only_plan_2026-11-15.md).
> AWS bootstraps and local-execution allowances below are historical. Portable
> notebooks/storage adapters are still to be implemented and verified.

Run from the repository root using `python -m cloud.phase2.<module>`.

- `inventory artifacts/star-v3 --s3-bucket mlcha-2026-908768512420 --output docs/phase2/expected-runs.json`:
  read-only S3 listing plus local public-prediction hash checks. `paper_eligible`
  remains false until training/reference provenance is independently audited.
- `run_matrix /prepared/lanl-auth --output /results/phase2 --cache /cache/phase2`:
  cloud-only canonical TGN/three-ablation matrix. Content-hashed source (including
  working-tree changes, trainers and reference adapters), registered protocol,
  dataset, grid, flags and epoch bound produce isolated run/cache identities.
  Requires `STAR_TGN_DEADLINE` as a future Unix-seconds deadline within ten hours.
  The launch still needs independent hard termination and checkpoint synchronization.
- `export_bundle RUN DATASET OUTPUT --warm-up-events N`: cloud-only reconstruction
  of exact saved training vocabularies, frozen scaling, weights and validation rule.
- `check_frozen_checkpoint CHECKPOINT COMPLETE_JSON --output RECEIPT`: allowed
  locally; verifies a real checkpoint hash, then compares two fresh frozen loads
  on artificial fixed feature vectors. It does not fit anything or evaluate a dataset.
- `regenerate_canonical RUNSET --training-source ARCHIVED_SOURCE --output NEW_OUTPUT`:
  cloud-only, requires all 20 canonical runs and verifies archived training source,
  artifact hashes, checkpoint fingerprints, validation selection and paired event
  identities. Regenerates primary metrics, all three registered alert budgets and
  all three paired AP contrasts with marginal/multiplicity-adjusted intervals.
  See `docs/phase2/session-03.md` and `docs/phase2/aws-second-account.md`.
- `flow_continue.py` (execute directly): source-pinned flow continuation prioritizing
  the saved attention/GRU experts and hybrid controls, then baselines, for seeds
  42-46. `flow_sync.py` publishes/restores hash-addressed checkpoint snapshots with
  commit-last pointers. See `docs/phase2/flow-session-02.md` for provenance,
  current budget and the focused 55-run inventory.

The canonical runner records `fresh`, `resumed`, or `loaded-completed` per
invocation, parameter fingerprints and flags. Historical shared caches are never
consulted. Compatibility field `training_seconds` in the inherited output format
is invocation time; use the explicit receipt and cumulative invocation records
when reporting total compute. Optimizer/resume and full dataset parity tests must
still run in the bounded cloud environment before launching this matrix.

New runs have their own 20-run expected inventory. Historical 750-run totals,
retrospective reference repairs, and future synthetic ablations are not conflated.
The current cost attribution and remaining-budget gate are recorded in
`docs/phase2/progress.md`; no worker was launched during the initial implementation.
