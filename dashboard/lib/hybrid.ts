import { z } from "zod";
import { API_BASE } from "@/lib/api";
import { eventListSchema, pathListSchema, type PathRecord } from "@/lib/contracts";
import type { GraphEvent } from "@/components/NetworkGraph";

const metric = z.number().finite();
export const hybridRunSchema = z.object({
  run_id: z.string(), model_name: z.string(), seed: z.number().int(),
  dataset_name: z.string(), dataset_label: z.string(), dataset_hash: z.string(),
  metrics: z.object({ average_precision: metric, recall: metric, f1: metric,
    false_alerts_per_million: metric, tp: metric, fp: metric, fn: metric, tn: metric }).passthrough(),
  supervision: z.string(), configuration: z.record(z.string(), z.unknown()),
  training_seconds: metric, replay_seconds: metric, rss_bytes: metric,
  expert_identities: z.record(z.string(), z.string()).nullable(),
  threshold: metric, threshold_semantics: z.enum(["strict", "inclusive"]),
  configured_alert_budget_per_million: metric, achieved_validation_alerts_per_million: metric,
  flow_features: z.boolean(), reference: z.unknown().optional(),
  path_metrics: z.record(z.string(), z.unknown()), protocol: z.record(z.string(), z.unknown()),
  integrity: z.string(),
});
export type HybridRun = z.infer<typeof hybridRunSchema>;

async function get<T>(path: string, schema: z.ZodType<T>): Promise<T> {
  const response = await fetch(`${API_BASE}/api/v3${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`Saved evidence request failed (${response.status})`);
  return schema.parse(await response.json());
}
export const getHybridRuns = () => get("/runs", z.array(hybridRunSchema));
export const getHybridEvents = (id: string, alerts: boolean) => get(`/runs/${encodeURIComponent(id)}/events?alerts_only=${alerts}&limit=2000`, eventListSchema);
export const getHybridPaths = (id: string) => get(`/runs/${encodeURIComponent(id)}/paths`, pathListSchema);
export const getHybridEvidence = (id: string, event: string) => get(`/runs/${encodeURIComponent(id)}/evidence/${encodeURIComponent(event)}`, eventListSchema);

export const modelNames: Record<string, string> = {
  star_tgn_hybrid: "STAR-TGN Hybrid", tgn_gru_mean: "Graph + GRU · mean",
  star_tgn: "STAR-TGN · legacy", star_tgn_v2: "STAR-TGN v2 · legacy",
  tgn: "TGN", tgn_attn: "TGN + attention", gru: "GRU", graphsage: "Static GraphSAGE",
  official_tgn: "Official TGN reference", rarity: "Pair rarity", isolation_forest: "Isolation Forest",
  xgboost_supervised: "XGBoost · supervised",
  star_tgn_hybrid_no_risk: "Hybrid · no risk", star_tgn_hybrid_no_path: "Hybrid · no path context",
  star_tgn_hybrid_no_sequence: "Hybrid · no sequence",
};

export function aggregateRuns(runs: HybridRun[]) {
  const models = [...new Set(runs.map((run) => run.model_name))];
  return models.map((model) => {
    const rows = runs.filter((run) => run.model_name === model);
    const values = rows.map((run) => run.metrics.average_precision);
    const mean = values.reduce((a, b) => a + b, 0) / values.length;
    const std = values.length > 1 ? Math.sqrt(values.reduce((total, value) => total + (value - mean) ** 2, 0) / (values.length - 1)) : 0;
    return { model, mean, std, count: rows.length, rows, supervised: rows[0].supervision === "supervised" };
  }).sort((a, b) => Number(a.supervised) - Number(b.supervised) || b.mean - a.mean);
}

export function matchingExpertControl(runs: Pick<HybridRun, "model_name" | "dataset_hash" | "seed" | "expert_identities">[], dataset: string, seed: number) {
  const pair = ["star_tgn_hybrid", "tgn_gru_mean"].map((model) => runs.find((run) => run.dataset_hash === dataset && run.seed === seed && run.model_name === model)?.expert_identities);
  return ["graph", "sequence"].every((key) => typeof pair[0]?.[key] === "string" && Boolean(pair[0][key]) && pair[0][key] === pair[1]?.[key]);
}

export function pathReviewEvents(path: PathRecord): GraphEvent[] {
  return path.edges.map((edge) => ({ event_id: edge.event_id, source: edge.source, destination: edge.destination, is_alert: true }));
}
