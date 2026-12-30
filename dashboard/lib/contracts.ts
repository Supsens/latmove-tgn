import { z } from "zod";

const scoreSchema = z.number().finite().min(0).max(1);
const nonEmpty = z.string().trim().min(1);
const thresholdSemanticsSchema = z.enum(["inclusive", "strict"]);

export const runInfoSchema = z.object({
  run_id: nonEmpty,
  dataset_name: nonEmpty,
  dataset_hash: nonEmpty,
  model_name: nonEmpty,
  seed: z.number().int(),
  alert_budget_per_million: z.number().int().nonnegative(),
  configured_alert_budget_per_million: z.number().int().nonnegative(),
  validation_event_count: z.number().int().positive(),
  target_validation_alert_count: z.number().int().nonnegative(),
  achieved_validation_alert_count: z.number().int().nonnegative(),
  achieved_validation_alerts_per_million: z.number().finite().nonnegative(),
  threshold_semantics: thresholdSemanticsSchema,
  event_count: z.number().int().nonnegative(),
  alert_count: z.number().int().nonnegative(),
  path_count: z.number().int().nonnegative(),
});

export const runSummarySchema = runInfoSchema.extend({
  threshold: scoreSchema,
  event_metrics: z.record(z.string(), z.unknown()),
  path_metrics: z.record(z.string(), z.unknown()),
  timing: z.record(z.string(), z.unknown()),
  memory: z.record(z.string(), z.unknown()),
});

export const eventRecordSchema = z.object({
  event_id: nonEmpty,
  timestamp_seconds: z.number().int().nonnegative(),
  source: nonEmpty,
  destination: nonEmpty,
  label: z.number().int().min(0).max(1),
  anomaly_score: scoreSchema,
  configured_alert_budget_per_million: z.number().int().nonnegative(),
  validation_event_count: z.number().int().positive(),
  target_validation_alert_count: z.number().int().nonnegative(),
  achieved_validation_alert_count: z.number().int().nonnegative(),
  achieved_validation_alerts_per_million: z.number().finite().nonnegative(),
  threshold: scoreSchema,
  threshold_semantics: thresholdSemanticsSchema,
  is_alert: z.boolean(),
  graph_score: scoreSchema.nullish(),
  sequence_score: scoreSchema.nullish(),
  gate: scoreSchema.nullish(),
  source_risk: scoreSchema.nullish(),
  destination_risk: scoreSchema.nullish(),
  risk_evidence: scoreSchema.nullish(),
  flow_coverage: scoreSchema.nullish(),
}).superRefine((event, context) => {
  const expected = event.threshold_semantics === "inclusive"
    ? event.anomaly_score >= event.threshold
    : event.anomaly_score > event.threshold;
  if (event.is_alert !== expected) {
    context.addIssue({ code: "custom", message: "alert flag must match score threshold" });
  }
});

export const pathEdgeSchema = z.object({
  event_id: nonEmpty,
  timestamp_seconds: z.number().int().nonnegative(),
  source: nonEmpty,
  destination: nonEmpty,
  anomaly_score: scoreSchema,
  threshold: scoreSchema,
  threshold_semantics: thresholdSemanticsSchema,
});

export const pathRecordSchema = z.object({
  path_id: nonEmpty,
  event_ids: z.array(nonEmpty).min(1),
  nodes: z.array(nonEmpty).min(2),
  score: scoreSchema,
  aggregation: nonEmpty,
  edges: z.array(pathEdgeSchema).min(1),
}).superRefine((path, context) => {
  if (path.nodes.length !== path.edges.length + 1) {
    context.addIssue({ code: "custom", message: "path nodes must describe every edge" });
  }
  if (path.event_ids.length !== path.edges.length) {
    context.addIssue({ code: "custom", message: "path event IDs must match edges" });
  }
  for (let index = 0; index < path.edges.length - 1; index += 1) {
    const current = path.edges[index];
    const following = path.edges[index + 1];
    if (current.destination !== following.source) {
      context.addIssue({ code: "custom", message: "path edges must be connected" });
    }
    if (current.timestamp_seconds >= following.timestamp_seconds) {
      context.addIssue({ code: "custom", message: "path edges must be chronological" });
    }
  }
});

const numericText = z.string().refine((value) => Number.isFinite(Number(value)), "must be numeric");
const seedsText = z.string().refine((value) => {
  try {
    const parsed: unknown = JSON.parse(value);
    return Array.isArray(parsed) && parsed.length > 0 && parsed.every(Number.isInteger);
  } catch {
    return false;
  }
}, "must contain one or more seeds");

export const comparisonRowSchema = z.object({
  dataset_name: nonEmpty,
  dataset_hash: nonEmpty,
  model_name: nonEmpty,
  alert_budget_per_million: numericText,
  configured_alert_budget_per_million: numericText,
  validation_event_count: numericText,
  target_validation_alert_count: numericText,
  seed_count: numericText,
  seeds: seedsText,
  f1_mean: numericText,
  f1_std: numericText,
  average_precision_mean: numericText,
  average_precision_std: numericText,
  false_alerts_mean: numericText,
  false_alerts_std: numericText,
  runtime_seconds_mean: numericText,
  runtime_seconds_std: numericText,
  memory_delta_mb_mean: numericText,
  memory_delta_mb_std: numericText,
}).passthrough();

export const runListSchema = z.array(runInfoSchema);
export const eventListSchema = z.array(eventRecordSchema);
export const pathListSchema = z.array(pathRecordSchema);
export const comparisonListSchema = z.array(comparisonRowSchema);

export type RunInfo = z.infer<typeof runInfoSchema>;
export type RunSummary = z.infer<typeof runSummarySchema>;
export type EventRecord = z.infer<typeof eventRecordSchema>;
export type PathRecord = z.infer<typeof pathRecordSchema>;
export type ComparisonRow = z.infer<typeof comparisonRowSchema>;

const riskValue = z.number().finite().min(0).max(1);

export const scenarioRunInfoSchema = z.object({
  run_id: nonEmpty,
  dataset: nonEmpty,
  scenario_digest: nonEmpty,
  model_name: nonEmpty,
  seed: z.number().int(),
  held_out_technique: nonEmpty,
  alert_budget_per_million: z.number().int().nonnegative(),
  has_risk_trail: z.boolean(),
  test_event_count: z.number().int().nonnegative(),
  test_path_count: z.number().int().nonnegative(),
  alert_count: z.number().int().nonnegative(),
  path_count: z.number().int().nonnegative(),
});

export const riskTrailEventSchema = z.object({
  event_id: nonEmpty,
  timestamp: z.number().int().nonnegative(),
  source: nonEmpty,
  destination: nonEmpty,
  score: scoreSchema,
  source_risk: riskValue,
  destination_risk: riskValue,
  novelty: riskValue,
});

export const hostRiskSchema = z.object({
  risk: riskValue,
  updated_at: z.number().int().nonnegative().nullable(),
});

export const riskTrailSchema = z.object({
  supported: z.boolean(),
  events: z.array(riskTrailEventSchema),
  hosts: z.record(z.string(), hostRiskSchema),
}).superRefine((trail, context) => {
  if (!trail.supported && trail.events.length > 0) {
    context.addIssue({ code: "custom", message: "unsupported trails must be empty" });
  }
  for (let index = 1; index < trail.events.length; index += 1) {
    if (trail.events[index].timestamp < trail.events[index - 1].timestamp) {
      context.addIssue({ code: "custom", message: "trail events must be chronological" });
      break;
    }
  }
});

export const scenarioRunListSchema = z.array(scenarioRunInfoSchema);
export const scenarioSummarySchema = z.array(z.record(z.string(), z.string()));

export type ScenarioRunInfo = z.infer<typeof scenarioRunInfoSchema>;
export type RiskTrailEvent = z.infer<typeof riskTrailEventSchema>;
export type HostRisk = z.infer<typeof hostRiskSchema>;
export type RiskTrail = z.infer<typeof riskTrailSchema>;
