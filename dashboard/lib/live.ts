import { z } from "zod";

export const decisionSchema = z.object({
  schema_version: z.literal("auth-decision-v1"),
  event_id: z.number().int().nonnegative(),
  environment_id: z.string(),
  processing_sequence: z.number().int().positive(),
  state_epoch: z.string(),
  model_name: z.string(),
  bundle_hash: z.string(),
  event_time_us: z.number().nonnegative(),
  received_time_us: z.number().nonnegative(),
  source_host: z.string(),
  destination_host: z.string(),
  anomaly_score: z.number().min(0).max(1),
  threshold: z.number().min(0).max(1),
  threshold_semantics: z.enum(["inclusive", "strict"]),
  is_alert: z.boolean(),
  calibration_status: z.literal("uncalibrated"),
  calibrated_probability: z.null(),
  warm_up: z.boolean(),
  missing_fields: z.array(z.string()),
  unknown_categories: z.array(z.string()),
  evidence_event_ids: z.array(z.number().int()),
  scoring_latency_ms: z.number().nonnegative(),
  receive_to_decision_ms: z.number().nonnegative(),
  original_event_ref: z.string(),
  original_record: z.string().nullable(),
});

export const healthSchema = z.object({
  ready: z.boolean(), failure: z.string().nullable(),
  environment_id: z.string(), mode: z.enum(["live", "replay", "demonstration"]),
  model_name: z.string(), bundle_hash: z.string(), state_epoch: z.string(),
  processing_sequence: z.number(), counts: z.record(z.string(), z.number()),
  warm_up: z.boolean(), oldest_pending_age_ms: z.number(),
  last_receive_time_us: z.number().nullable(), lateness_ms: z.number(),
  capacity_events: z.number(), capacity_hosts: z.number(),
});

export type LiveDecision = z.infer<typeof decisionSchema>;
export type LiveHealth = z.infer<typeof healthSchema>;

export async function liveHealth(base: string, token: string, signal: AbortSignal) {
  const response = await fetch(`${base}/live/health`, {
    headers: { Authorization: `Bearer ${token}` }, signal, cache: "no-store",
  });
  if (!response.ok) throw new Error(`Live API returned ${response.status}`);
  return healthSchema.parse(await response.json());
}

// fetch supports Authorization headers. Native EventSource would require a cookie
// or a token in the URL. The cursor advances only after a validated decision.
export async function streamDecisions(base: string, token: string, after: number,
  signal: AbortSignal, onDecision: (decision: LiveDecision) => void) {
  const response = await fetch(`${base}/live/stream`, {
    headers: { Authorization: `Bearer ${token}`, "Last-Event-ID": String(after) },
    signal, cache: "no-store",
  });
  if (!response.ok || !response.body) throw new Error(`Stream returned ${response.status}`);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer += decoder.decode(chunk.value, { stream: true });
      if (buffer.length > 1_000_000) throw new Error("SSE frame exceeded supported size");
      let boundary: number;
      while ((boundary = buffer.indexOf("\n\n")) >= 0) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const data = frame.split("\n").filter((line) => line.startsWith("data: "))
          .map((line) => line.slice(6)).join("\n");
        if (data) onDecision(decisionSchema.parse(JSON.parse(data)));
      }
    }
  } finally {
    await reader.cancel();
    reader.releaseLock();
  }
}
