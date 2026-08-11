import { z, ZodError, type ZodType } from "zod";

import {
  comparisonListSchema,
  eventListSchema,
  pathListSchema,
  runListSchema,
  runSummarySchema,
  type ComparisonRow,
  type EventRecord,
  type PathRecord,
  type RunInfo,
  type RunSummary,
} from "@/lib/contracts";
import { eventWindowQuery } from "@/lib/time";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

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
