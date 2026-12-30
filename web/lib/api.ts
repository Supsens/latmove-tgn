import type { AlertState, EventRow, GraphState, Meta } from "./types";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) throw new Error(`${path} ${res.status}`);
  return res.json() as Promise<T>;
}

export const api = {
  meta: () => req<Meta>("/api/meta"),
  reset: () => req<{ ok: boolean }>("/api/reset", { method: "POST" }),
  step: (n = 16) =>
    req<{ events: EventRow[]; alert: AlertState; graph: GraphState; cursor: number }>(
      `/api/step?n=${n}`,
      { method: "POST" },
    ),
  attack: () => req<{ queued: number; hops: EventRow[] }>("/api/attack", { method: "POST" }),
};
