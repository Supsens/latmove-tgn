"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { PathDiagram } from "@/components/PathDiagram";
import { api } from "@/lib/api";
import type { AlertState, EventRow, GraphState, Meta } from "@/lib/types";

export function Console() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [events, setEvents] = useState<EventRow[]>([]);
  const [alert, setAlert] = useState<AlertState>(null);
  const [graph, setGraph] = useState<GraphState>({ path: [], hops: [], recent: [] });
  const [playing, setPlaying] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    api
      .meta()
      .then(setMeta)
      .catch((e: Error) => setError(`Backend not reachable. Start FastAPI on :8001. ${e.message}`));
  }, []);

  const stop = useCallback(() => {
    setPlaying(false);
    if (timer.current) window.clearInterval(timer.current);
    timer.current = null;
  }, []);

  const tick = useCallback(async () => {
    const data = await api.step(12);
    setEvents((prev) => [...data.events, ...prev].slice(0, 250));
    setAlert(data.alert);
    setGraph(data.graph);
  }, []);

  const play = async () => {
    if (playing) return;
    setError(null);
    setPlaying(true);
    await tick();
    timer.current = window.setInterval(() => {
      tick().catch((e: Error) => {
        setError(e.message);
        stop();
      });
    }, 850);
  };

  const reset = async () => {
    stop();
    await api.reset();
    setEvents([]);
    setAlert(null);
    setGraph({ path: [], hops: [], recent: [] });
  };

  const inject = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.attack();
      for (let i = 0; i < 8; i++) await tick();
    } catch (e) {
      setError(e instanceof Error ? e.message : "inject failed");
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => () => stop(), [stop]);

  const thr = meta?.threshold ?? 0.5;

  return (
    <div className="flex h-full min-h-0 flex-col bg-canvas text-parchment">
      <header className="flex shrink-0 items-end justify-between gap-4 border-b border-line px-4 py-3">
        <div>
          <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-stone">LANL · TGN</p>
          <h1 className="text-[17px] font-medium tracking-tight">Temporal graph IDS</h1>
          <p className="mt-0.5 text-[12px] text-ash">Hosts as nodes. Time-ordered edges. Path is the output.</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={play} className="rounded-[6px] bg-earth px-3 py-1.5 text-[12px] text-ash">
            Replay
          </button>
          <button type="button" onClick={stop} className="rounded-[6px] border border-line px-3 py-1.5 text-[12px] text-stone">
            Pause
          </button>
          <button
            type="button"
            onClick={inject}
            disabled={busy}
            className="rounded-[6px] border border-alert px-3 py-1.5 text-[12px] text-alert disabled:opacity-50"
          >
            Inject lateral movement
          </button>
          <button type="button" onClick={reset} className="rounded-[6px] border border-line px-3 py-1.5 text-[12px] text-stone">
            Reset
          </button>
        </div>
      </header>
      {error && <p className="border-b border-line px-4 py-2 font-mono text-[12px] text-alert">{error}</p>}
      <main className="grid min-h-0 flex-1 grid-cols-[minmax(260px,1fr)_minmax(380px,1.45fr)_minmax(240px,0.9fr)]">
        <section className="flex min-h-0 flex-col border-r border-line bg-surface">
          <h2 className="shrink-0 px-3 py-2 text-[11px] font-medium uppercase tracking-[0.12em] text-stone">Events</h2>
          <div className="min-h-0 flex-1 overflow-auto">
            <table className="w-full border-collapse font-mono text-[11px]">
              <thead className="sticky top-0 bg-surface">
                <tr className="text-left text-stone">
                  <th className="px-2 py-1 font-medium">t</th>
                  <th className="px-2 py-1 font-medium">src</th>
                  <th className="px-2 py-1 font-medium">dst</th>
                  <th className="px-2 py-1 font-medium">risk</th>
                </tr>
              </thead>
              <tbody>
                {events.map((e, i) => (
                  <tr
                    key={`${e.t}-${e.src}-${e.dst}-${i}`}
                    className="border-t border-line"
                    style={{ boxShadow: e.risk >= thr || e.injected ? "inset 3px 0 0 var(--alert)" : undefined }}
                  >
                    <td className="px-2 py-1 text-stone">{e.t}</td>
                    <td className="px-2 py-1">{e.src}</td>
                    <td className="px-2 py-1">{e.dst}</td>
                    <td className="px-2 py-1" style={{ color: e.injected ? "var(--alert)" : undefined }}>
                      {e.risk.toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
        <section className="min-h-0 border-r border-line bg-canvas">
          <PathDiagram path={graph.path} hops={graph.hops} recent={graph.recent.length ? graph.recent : events} />
        </section>
        <aside className="flex min-h-0 flex-col bg-surface">
          <h2 className="px-3 py-2 text-[11px] font-medium uppercase tracking-[0.12em] text-stone">Alert</h2>
          <div className="min-h-0 flex-1 overflow-auto px-3 pb-4">
            {!alert || alert.path.length < 2 ? (
              <p className="text-[13px] text-stone">No alert. Injected chains and high-risk hops show up here as a host sequence.</p>
            ) : (
              <>
                <p className="font-mono text-[13px] leading-relaxed">{alert.path.join(" → ")}</p>
                <p className="mt-2 text-[12px] text-ash">
                  Delay {alert.delay ?? "—"}s · threshold {alert.threshold.toFixed(2)}
                </p>
                <table className="mt-3 w-full font-mono text-[11px]">
                  <thead>
                    <tr className="text-left text-stone">
                      <th className="py-1 font-medium">#</th>
                      <th className="py-1 font-medium">src</th>
                      <th className="py-1 font-medium">dst</th>
                      <th className="py-1 font-medium">risk</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alert.hops.map((h, i) => (
                      <tr key={`${h.index}-${i}`} className="border-t border-line">
                        <td className="py-1 text-stone">{i + 1}</td>
                        <td className="py-1">{h.src}</td>
                        <td className="py-1">{h.dst}</td>
                        <td className="py-1">{h.risk.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="mt-3 text-[13px] leading-relaxed text-ash">{alert.explanation}</p>
              </>
            )}
            {meta && (
              <dl className="mt-6 space-y-1 font-mono text-[11px] text-stone">
                <div>nodes {meta.n_nodes}</div>
                <div>events {meta.n_events}</div>
                <div>checkpoint {meta.has_checkpoint ? "yes" : "no"}</div>
                <div>threshold {meta.threshold.toFixed(3)}</div>
              </dl>
            )}
          </div>
        </aside>
      </main>
    </div>
  );
}
