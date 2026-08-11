export function formatScore(score: number): string {
  return `${(score * 100).toFixed(1)}%`;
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
