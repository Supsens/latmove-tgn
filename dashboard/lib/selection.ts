import type { ComparisonRow, RunInfo } from "@/lib/contracts";

export function comparisonRowsForRun(
  rows: ComparisonRow[],
  run: RunInfo,
): ComparisonRow[] {
  return rows.filter((row) => (
    row.dataset_hash === run.dataset_hash
    && row.configured_alert_budget_per_million
      === String(run.configured_alert_budget_per_million)
  ));
}

export function inspectionRunForModel(
  runs: RunInfo[],
  current: RunInfo,
  modelName: string,
): RunInfo | undefined {
  return runs
    .filter((run) => (
      run.model_name === modelName
      && run.dataset_hash === current.dataset_hash
      && run.configured_alert_budget_per_million
        === current.configured_alert_budget_per_million
    ))
    .toSorted((left, right) => (
      Number(left.seed !== current.seed) - Number(right.seed !== current.seed)
      || left.seed - right.seed
      || left.run_id.localeCompare(right.run_id)
    ))[0];
}
