import { describe, expect, it } from "vitest";

import { comparisonRowsForRun, inspectionRunForModel } from "@/lib/selection";
import { comparisonRowSchema, runInfoSchema } from "@/lib/contracts";

const current = runInfoSchema.parse({
  run_id: "tgn-a-s43",
  dataset_name: "lanl",
  dataset_hash: "dataset-a",
  model_name: "tgn",
  seed: 43,
  alert_budget_per_million: 100,
  configured_alert_budget_per_million: 100,
  validation_event_count: 1000,
  target_validation_alert_count: 1,
  achieved_validation_alert_count: 1,
  achieved_validation_alerts_per_million: 1000,
  threshold_semantics: "inclusive",
  event_count: 50_000,
  alert_count: 3_000,
  path_count: 1,
});

function run(run_id: string, dataset_hash: string, seed: number, budget: number) {
  return runInfoSchema.parse({
    ...current,
    run_id,
    dataset_hash,
    seed,
    alert_budget_per_million: budget,
    configured_alert_budget_per_million: budget,
    model_name: "graphsage",
  });
}

function row(dataset_hash: string, budget: string) {
  return comparisonRowSchema.parse({
    dataset_name: "lanl",
    dataset_hash,
    model_name: "graphsage",
    alert_budget_per_million: budget,
    configured_alert_budget_per_million: budget,
    validation_event_count: "1000",
    target_validation_alert_count: "1",
    seed_count: "3",
    seeds: "[42, 43, 44]",
    f1_mean: "0.8",
    f1_std: "0.1",
    average_precision_mean: "0.9",
    average_precision_std: "0.1",
    false_alerts_mean: "10",
    false_alerts_std: "1",
    runtime_seconds_mean: "2",
    runtime_seconds_std: "0.1",
    memory_delta_mb_mean: "4",
    memory_delta_mb_std: "0.1",
  });
}

describe("dashboard selection", () => {
  it("filters comparison rows by dataset identity and configured budget", () => {
    const matching = row("dataset-a", "100");
    expect(comparisonRowsForRun([
      matching,
      row("dataset-b", "100"),
      row("dataset-a", "1000"),
    ], current)).toEqual([matching]);
  });

  it("resolves model inspection to a matching immutable run and prefers the seed", () => {
    const preferred = run("graph-a-s43", "dataset-a", 43, 100);
    const selected = inspectionRunForModel([
      run("graph-b-s43", "dataset-b", 43, 100),
      run("graph-a-s42", "dataset-a", 42, 100),
      run("graph-a-s43-b1000", "dataset-a", 43, 1000),
      preferred,
    ], current, "graphsage");

    expect(selected?.run_id).toBe("graph-a-s43");
  });

  it("does not fall back to another seed when the selected seed is absent", () => {
    const selected = inspectionRunForModel([
      run("graph-a-s42", "dataset-a", 42, 100),
      run("graph-a-s44", "dataset-a", 44, 100),
    ], current, "graphsage");

    expect(selected).toBeUndefined();
  });
});
