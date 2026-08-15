export function formatScore(score: number): string {
  return `${(score * 100).toFixed(1)}%`;
}

export function formatRatio(value: number): string {
  if (!Number.isFinite(value)) return "—";
  if (value === 0) return "0";
  const magnitude = Math.abs(value);
  if (magnitude < 0.0001) return value.toExponential(2);
  return value.toFixed(4);
}

export function liveEventMetrics(events: Array<{ label: number; is_alert: boolean }>): {
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  precision: number;
  recall: number;
  f1: number;
  seen: number;
  alerts: number;
} {
  let tp = 0;
  let fp = 0;
  let fn = 0;
  let tn = 0;
  for (const event of events) {
    const predicted = event.is_alert;
    const positive = event.label === 1;
    if (predicted && positive) tp += 1;
    else if (predicted && !positive) fp += 1;
    else if (!predicted && positive) fn += 1;
    else tn += 1;
  }
  const precision = tp + fp ? tp / (tp + fp) : 0;
  const recall = tp + fn ? tp / (tp + fn) : 0;
  const f1 = precision + recall ? (2 * precision * recall) / (precision + recall) : 0;
  return {
    tp,
    fp,
    fn,
    tn,
    precision,
    recall,
    f1,
    seen: events.length,
    alerts: tp + fp,
  };
}

export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    throw new Error("relative seconds must be a non-negative finite number");
  }
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const remainder = total % 60;
  if (hours > 0) {
    return `${hours}h ${minutes.toString().padStart(2, "0")}m ${remainder.toString().padStart(2, "0")}s`;
  }
  if (minutes > 0) {
    return `${minutes}m ${remainder.toString().padStart(2, "0")}s`;
  }
  return `${remainder}s`;
}

export function eventWindowQuery(fromSeconds: number, toSeconds: number): URLSearchParams {
  const from = Math.floor(fromSeconds);
  const to = Math.floor(toSeconds);
  if (from < 0 || to < 0 || from >= to) {
    throw new Error("event window must be a non-negative half-open interval");
  }
  return new URLSearchParams({ from_seconds: String(from), to_seconds: String(to) });
}

export function metricNumber(record: Record<string, unknown>, key: string): number | null {
  const value = record[key];
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}
