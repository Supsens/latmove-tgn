"use client";

import Link from "next/link";
import { ShieldAlert, Swords, Radio, RotateCcw } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { getDemoState, postDemo } from "@/lib/api";

interface DemoEvent {
  event_id: string;
  timestamp: number;
  source: string;
  destination: string;
  user: string;
  technique: string;
  is_attack: boolean;
  score: number;
  is_alert: boolean;
  reasons: string[];
}

interface DemoSnapshot {
  detected: boolean;
  detection_delay_seconds: number | null;
  detector_note: string;
  metrics: {
    events: number;
    alerts: number;
    tp: number;
    fp: number;
    fn: number;
    precision: number;
    recall: number;
    f1: number;
  };
  path: { nodes: string[]; edges: DemoEvent[] };
  events: DemoEvent[];
}

function asSnapshot(payload: Record<string, unknown>): DemoSnapshot {
  return payload as unknown as DemoSnapshot;
}

export function DemoConsole() {
  const [state, setState] = useState<DemoSnapshot | null>(null);
  const [live, setLive] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = async (payload?: Record<string, unknown>) => {
    try {
      setState(asSnapshot(payload ?? await getDemoState()));
      setError(null);
    } catch {
      setError("Start the API with start_app.ps1, then retry.");
    }
  };

  useEffect(() => {
    void postDemo("/reset").then(refresh).catch(() => refresh());
  }, []);

  useEffect(() => {
    if (!live) return;
    const timer = window.setInterval(() => {
      void postDemo("/tick").then(refresh).catch(() => undefined);
    }, 700);
    return () => window.clearInterval(timer);
  }, [live]);

  const latestAlert = useMemo(
    () => state?.events.slice().reverse().find((event) => event.is_alert) ?? null,
    [state],
  );

  if (error) {
    return <main className="demo-shell"><div className="demo-banner miss"><h1>Demo API unavailable</h1><p>{error}</p></div></main>;
  }
  if (!state) {
    return <main className="demo-shell"><p className="demo-kicker">Warming the corporate login graph…</p></main>;
  }

  return (
    <main className="demo-shell">
      <header className="demo-top">
        <div>
          <p className="demo-kicker">Jury prototype · live detector</p>
          <h1>Lateral Movement Watch</h1>
          <p>Normal staff logins flow on the left. Press the red button to launch a 3-hop attack. The same pair-rarity detector from the research comparison scores every edge before it is added to memory.</p>
        </div>
        <nav className="demo-nav">
          <Link href="/research">LANL research lab</Link>
          <Link href="/hybrid">STAR-TGN Hybrid</Link>
        </nav>
      </header>

      {state.detected ? (
        <section className="demo-banner hit" role="status">
          <ShieldAlert size={28} />
          <div>
            <strong>Lateral movement detected</strong>
            <p>
              Path {state.path.nodes.join(" → ")} · first alert in {state.detection_delay_seconds ?? 0}s of LANL-relative demo time ·
              F1 {(state.metrics.f1 * 100).toFixed(0)}% on this controlled session
            </p>
          </div>
        </section>
      ) : (
        <section className="demo-banner wait" role="status">
          <Radio size={22} />
          <div>
            <strong>Watching normal authentications</strong>
            <p>The model has already learned routine workstation → DC / mail pairs. A new jump-host path will score as rare.</p>
          </div>
        </section>
      )}

      <div className="demo-actions">
        <button className="demo-attack" onClick={() => { setLive(true); void postDemo("/attack").then(refresh); }} type="button">
          <Swords size={18} /> Launch lateral attack
        </button>
        <button className="demo-ghost" onClick={() => setLive((value) => !value)} type="button">
          {live ? "Pause live traffic" : "Resume live traffic"}
        </button>
        <button className="demo-ghost" onClick={() => { setLive(true); void postDemo("/reset").then(refresh); }} type="button">
          <RotateCcw size={16} /> Reset demo
        </button>
      </div>

      <section className="demo-metrics" aria-label="Live demo metrics">
        {[
          ["Precision", state.metrics.precision],
          ["Recall", state.metrics.recall],
          ["F1", state.metrics.f1],
          ["Alerts", state.metrics.alerts],
        ].map(([label, value]) => (
          <article key={String(label)}>
            <span>{label}</span>
            <strong>{typeof value === "number" && value <= 1 && label !== "Alerts" ? `${(value * 100).toFixed(0)}%` : value}</strong>
          </article>
        ))}
      </section>

      <section className="demo-grid">
        <article className="demo-path">
          <h2>Detected attack path</h2>
          {state.path.nodes.length ? (
            <ol>
              {state.path.nodes.map((node, index) => (
                <li key={node}><span>Hop {index}</span><strong>{node}</strong></li>
              ))}
            </ol>
          ) : (
            <p>No attack edges yet. Launch the attack to plant WS-07 → JUMP-01 → DC-01 → FILES-01.</p>
          )}
          <p className="demo-note">{state.detector_note}</p>
        </article>
        <article className="demo-feed">
          <h2>Live authentication feed</h2>
          <ul>
            {state.events.slice().reverse().slice(0, 14).map((event) => (
              <li className={event.is_alert ? "alert" : ""} key={event.event_id}>
                <strong>{event.source} → {event.destination}</strong>
                <span>{event.technique} · score {event.score.toFixed(2)} {event.is_alert ? "· ALERT" : ""}</span>
              </li>
            ))}
          </ul>
        </article>
        <article className="demo-why">
          <h2>Why this alert fired</h2>
          {latestAlert ? (
            <>
              <p><strong>{latestAlert.source} → {latestAlert.destination}</strong> by {latestAlert.user}</p>
              <ul>{latestAlert.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>
            </>
          ) : (
            <p>Alerts appear when a host pair was never observed in the warm-up of normal logins.</p>
          )}
        </article>
      </section>
    </main>
  );
}
