# Paper Audit Remediation Plan

> **Delivered-scope notice (2026-08-12):** The production matrix does not
> implement or execute the proposed controlled-scenario adapter,
> path-ground-truth metrics, or unseen-technique metrics. LANL reconstructed
> alert sequences are exploratory and unvalidated; no controlled-scenario result
> is claimable from this prototype.

**Goal:** Remove all known validity and regeneration blockers before the real LANL paper matrix, while preserving the score-before-observe temporal protocol and honest claims.

## Global constraints

- Work only in the existing `implementation` worktree.
- Use tests first for every behavioral repair.
- Do not alter, stop, or delete the active resumable LANL download.
- Do not fabricate or tune results to make TGN win.
- Keep configured target alert budgets separate from achieved validation alert rates.
- Result generation must consume one exact experiment run set and reject an incomplete or heterogeneous matrix.
- LANL event results must be described as results on the deterministic enriched case-control subset, not the full operational stream.
- Controlled-scenario claims must be removed unless the scenario is actually run and reported end to end.

### Task 1: Make recurrent temporal modules genuinely trainable

- Add gradient/loss regression tests for GRU and TGN recurrent components.
- Implement bounded truncated backpropagation through time while retaining score-before-observe and timestamp-atomic behavior.
- Verify checkpoint save/load and existing model tests.

### Task 2: Bind results to an exact experiment matrix

- Persist an atomic active run-set manifest containing config fingerprint, dataset hash, expected models, seeds, budgets, and exact run IDs.
- Build results only from those IDs; ignore unrelated directories and reject missing, duplicate, partial, or heterogeneous expected combinations.
- Make `run_project.ps1 -ReuseArtifacts` require the matching manifest.
- Add mixed-root, missing-run, duplicate, and partial-matrix regression tests.

### Task 3: Enforce alert budgets and correct metric reporting

- Replace a raw threshold with a threshold rule that records inclusive/strict tie handling, target count, achieved count, and achieved validation alerts per million.
- Never exceed the configured target count because of ties; allow zero alerts when the requested budget is below finite validation resolution.
- Raise paper validation capacity to make 10/M resolvable.
- Preserve missing detection delay as unavailable rather than zero.
- Select summary leaders within one explicit comparison budget.
- Standardize the false-alert denominator as benign test events.

### Task 4: Remove label-conditioned covariates and unseen-host state sharing

- Select benign rows without using future attack timestamps; preserve all positive events plus deterministic benign sampling and disclose the enriched case-control scope.
- Key GRU online state by actual host identity and give unseen TGN hosts distinct runtime state.
- Prevent known historical directed edges from being sampled as negatives.
- Add causal-selection, unseen-host, and negative-sampling regression tests.

### Task 5: Strengthen artifact integrity and correct unsupported UI/docs claims

- Require exact artifact-hash key sets and recompute alert flags from the recorded threshold rule.
- Validate results before API/dashboard launch.
- Relabel reconstructed LANL paths as unvalidated and remove claims that the controlled scenario is part of the paper matrix.
- Document target versus achieved alert rates, subset scope, false-alert denominator, CPU/runtime expectations, and exact regeneration behavior.
- Add a safe service stop path and make alternate dashboard port CORS work.

### Task 6: Execute and verify the real-data deliverable

- Finish and integrity-check the resumable LANL download.
- Preprocess and audit the paper subset.
- Run the exact model/seed/budget/ablation matrix.
- Build, delete, and deterministically rebuild results from the active run-set manifest.
- Run backend, typing, lint, frontend, production-build, browser, API, and regeneration verification.
- Review all generated claims against metrics, merge to the requested project root, and write the detailed handoff.
