# Task 3 report: enforce alert budgets and correct metric reporting

## Status

Complete. Task 3 was implemented with test-first regressions, full backend verification,
and dashboard contract verification.

## Design

- Introduced frozen `AlertThresholdRule` and a single `apply_alert_threshold` decision
  function.
- The configured validation target is `floor(n * configured_budget / 1_000_000)`, capped
  at `n`. A zero target uses strict `> 1.0`, so no valid score alerts.
- For positive targets, the kth score is selected. Inclusive semantics are retained only
  when they do not exceed the target; otherwise strict semantics prevent tied-score alert
  explosions.
- Propagated configured target, target/achieved validation counts, achieved validation
  alerts per million, threshold, and semantics through protocol results, source and derived
  manifests, score/alert artifacts, immutable run contracts, API/dashboard contracts, and
  per-seed/comparison provenance.
- Preserved missing detection delays as null and aggregated only observed delays; summaries
  with no observed delay emit null statistics plus an observed count of zero.
- Restricted every generated summary leader to the primary comparison target.
- Used configured `experiment.bootstrap_samples` when configuration is supplied to results
  generation and recorded it in the results manifest.
- Raised the paper validation cap to 100,000 and standardized user-facing false-alert
  wording to “false alerts per million benign test events.”

## Tests and results

- TDD red/green regressions cover distinct exact-k selection, tied scores, sub-resolution
  zero alerts, strict event decisions, source and derived run provenance, validation-time
  decision reconstruction, null delays, observed-only delay aggregation, cross-target
  summary leaders, configured bootstrap provenance, API rule fields, and dashboard strict
  semantics.
- `python -m pytest -q`: **120 passed**, 1 upstream deprecation warning, in 79.47s.
- `ruff check src tests`: **all checks passed**.
- `mypy src`: **success**, 52 source files.
- `npm test -- --run`: **8 passed** across 4 dashboard test files.
- `npm run typecheck`: **passed**.

## Self-review

- Confirmed source and derived runs use the same selector and shared decision function.
- Confirmed strict equality never alerts, inclusive equality alerts only when validation ties
  remain within the target, and zero targets remain representable.
- Confirmed configured targets are not relabelled as achieved budgets.
- Confirmed false-alert arithmetic still uses benign test events as its denominator.
- Confirmed the unrelated remediation-plan file already present in the worktree is excluded
  from this task's commit.
- Confirmed no preprocessing/model-state/negative-sampling, active LANL download/data, or
  scenario-claim work was included.

## Commit

Task 3 is committed in the commit containing this report with subject
`Enforce alert budgets and metric reporting`.

## Concerns

- Previously generated run artifacts use the old manifest/parquet schema and must be
  regenerated; the stricter validator intentionally rejects them rather than guessing rule
  semantics.
- The full pytest run reports one existing Starlette/httpx deprecation warning; it does not
  affect test outcomes.
