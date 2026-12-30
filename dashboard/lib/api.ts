import { z, ZodError, type ZodType } from "zod";

import {
  comparisonListSchema,
  eventListSchema,
  pathListSchema,
  riskTrailSchema,
  runListSchema,
  runSummarySchema,
  scenarioRunListSchema,
  scenarioSummarySchema,
  type ComparisonRow,
  type EventRecord,
  type PathRecord,
  type RiskTrail,
  type RunInfo,
  type RunSummary,
  type ScenarioRunInfo,
} from "@/lib/contracts";
import { eventWindowQuery } from "@/lib/time";

export const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ArtifactContractError extends Error {
  constructor(public readonly cause: ZodError) {
    super("Saved artifact failed the dashboard contract");
    this.name = "ArtifactContractError";
  }
}

async function request<T>(path: string, schema: ZodType<T>): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Research API returned ${response.status} for ${path}`);
  }
  const payload: unknown = await response.json();
  try {
    return schema.parse(payload);
  } catch (error) {
    if (error instanceof z.ZodError) {
      throw new ArtifactContractError(error);
    }
    throw error;
  }
}

export function getRuns(): Promise<RunInfo[]> {
  return request("/api/v1/runs", runListSchema);
}

export function getSummary(runId: string): Promise<RunSummary> {
  return request(`/api/v1/runs/${encodeURIComponent(runId)}/summary`, runSummarySchema);
}

export function getEvents(
  runId: string,
  fromSeconds?: number,
  toSeconds?: number,
): Promise<EventRecord[]> {
  const query = fromSeconds === undefined || toSeconds === undefined
    ? ""
    : `?${eventWindowQuery(fromSeconds, toSeconds)}`;
  return request(`/api/v1/runs/${encodeURIComponent(runId)}/events${query}`, eventListSchema);
}

export function getAlertEvents(runId: string, limit = 2_000): Promise<EventRecord[]> {
  const query = new URLSearchParams({ alerts_only: "true", limit: String(limit) });
  return request(
    `/api/v1/runs/${encodeURIComponent(runId)}/events?${query.toString()}`,
    eventListSchema,
  );
}

export function getPaths(runId: string): Promise<PathRecord[]> {
  return request(`/api/v1/runs/${encodeURIComponent(runId)}/paths`, pathListSchema);
}

export function getComparison(): Promise<ComparisonRow[]> {
  return request("/api/v1/results/comparison", comparisonListSchema);
}

export function getScenarioRuns(): Promise<ScenarioRunInfo[]> {
  return request("/api/v1/scenario/runs", scenarioRunListSchema);
}

export function getScenarioResult(runId: string): Promise<Record<string, unknown>> {
  const schema = z.record(z.string(), z.unknown());
  return request(`/api/v1/scenario/runs/${encodeURIComponent(runId)}/result`, schema);
}

export function getScenarioRiskTrail(runId: string): Promise<RiskTrail> {
  return request(`/api/v1/scenario/runs/${encodeURIComponent(runId)}/risk-trail`, riskTrailSchema);
}

export function getScenarioSummary(name = "metrics.csv"): Promise<Record<string, string>[]> {
  const query = new URLSearchParams({ name });
  return request(`/api/v1/scenario/summary?${query.toString()}`, scenarioSummarySchema);
}

export const runtimeSchema = z.object({
  cuda_available: z.boolean(),
  device: z.string(),
  cuda_device_name: z.string().nullable(),
});

export type RuntimeInfo = z.infer<typeof runtimeSchema>;

export function getRuntime(): Promise<RuntimeInfo> {
  return request("/api/v1/runtime", runtimeSchema);
}

export function streamUrl(runId: string, limit = 500): string {
  const query = new URLSearchParams({ limit: String(limit) });
  return `${API_BASE}/api/v1/runs/${encodeURIComponent(runId)}/stream?${query.toString()}`;
}

export async function postDemo(path: "/reset" | "/attack" | "/tick"): Promise<Record<string, unknown>> {
  const response = await fetch(`${API_BASE}/api/v1/demo${path}`, { method: "POST", cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Demo API returned ${response.status}`);
  }
  return response.json() as Promise<Record<string, unknown>>;
}

export async function getDemoState(): Promise<Record<string, unknown>> {
  const response = await fetch(`${API_BASE}/api/v1/demo/state`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`Demo API returned ${response.status}`);
  }
  return response.json() as Promise<Record<string, unknown>>;
}
