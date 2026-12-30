"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { liveHealth, streamDecisions, type LiveDecision, type LiveHealth } from "@/lib/live";
import styles from "./LiveConsole.module.css";

export function LiveConsole() {
  const [base, setBase] = useState("http://127.0.0.1:8014");
  const [token, setToken] = useState("");
  const [connection, setConnection] = useState<{ base: string; token: string } | null>(null);
  const [health, setHealth] = useState<LiveHealth | null>(null);
  const [events, setEvents] = useState<LiveDecision[]>([]);
  const [selected, setSelected] = useState<LiveDecision | null>(null);
  const [status, setStatus] = useState("Disconnected");

  useEffect(() => {
    if (!connection) return;
    const controller = new AbortController();
    let cursor = 0;
    let epoch = "";
    let timer: ReturnType<typeof setTimeout> | undefined;
    let retryTimer: ReturnType<typeof setTimeout> | undefined;
    const refresh = async () => {
      try {
        const next = await liveHealth(connection.base, connection.token, controller.signal);
        if (epoch && epoch !== next.state_epoch) {
          setStatus("State epoch changed. Reconnect to the new journal.");
          controller.abort();
          return;
        }
        epoch = next.state_epoch;
        setHealth(next);
        if (!next.ready) setStatus(`Scorer halted: ${next.failure}`);
      } catch (error) {
        if (!controller.signal.aborted) setStatus(String(error));
      }
      if (!controller.signal.aborted) timer = setTimeout(refresh, 3000);
    };
    const stream = async () => {
      try {
        setStatus("Connecting");
        await streamDecisions(connection.base, connection.token, cursor, controller.signal, (event) => {
          if (epoch && epoch !== event.state_epoch) throw new Error("State epoch changed; reconnect required");
          epoch = event.state_epoch;
          if (event.processing_sequence <= cursor) return;
          cursor = event.processing_sequence;
          setEvents((current) => [...current, event].slice(-200));
          setStatus("Receiving persisted decisions");
        });
      } catch (error) {
        if (!controller.signal.aborted) setStatus(`${String(error)} — reconnecting`);
      }
      if (!controller.signal.aborted) retryTimer = setTimeout(stream, 1000);
    };
    void refresh();
    void stream();
    return () => {
      controller.abort();
      clearTimeout(timer);
      clearTimeout(retryTimer);
    };
  }, [connection]);

  const event = selected ?? events.at(-1);
  const latencies = events.map((row) => row.scoring_latency_ms).sort((a, b) => a - b);
  const p95 = latencies.length ? latencies[Math.ceil(latencies.length * .95) - 1] : null;
  const recent = events.slice(-12);
  const hosts = Array.from(new Set(recent.flatMap((row) => [row.source_host, row.destination_host])));
  const point = (host: string) => {
    const angle = hosts.indexOf(host) / Math.max(hosts.length, 1) * Math.PI * 2;
    return { x: 300 + Math.cos(angle) * 215, y: 150 + Math.sin(angle) * 110 };
  };

  return <main className={styles.console}>
    <header className={styles.header}>
      <div><p className={styles.eyebrow}>PHASE 2 · STREAMING INFERENCE</p>
        <h1>Live authentication console</h1>
        <p>New scores from a frozen model. Collection continues independently of this view.</p></div>
      <Link href="/hybrid">Saved research evidence ↗</Link>
    </header>
    <form className={styles.connect} onSubmit={(e) => {
      e.preventDefault(); setEvents([]); setHealth(null); setSelected(null);
      setConnection({ base: base.replace(/\/$/, ""), token });
    }}>
      <label>API URL<input type="url" required value={base} onChange={(e) => setBase(e.target.value)} /></label>
      <label>Read-only token<input type="password" required autoComplete="off" value={token}
        onChange={(e) => setToken(e.target.value)} /></label>
      <button type="submit">Connect</button>
      <button type="button" onClick={() => { setConnection(null); setStatus("Disconnected"); }}>Disconnect</button>
    </form>
    <p role="status" className={styles.status}>{status}</p>
    {health && <>
      <section className={styles.identity}>
        <strong>{health.mode.toUpperCase()} · {health.model_name}</strong>
        <span>{health.environment_id} · {health.warm_up ? "Warming up" : "Warm-up complete"}</span>
        <code>bundle {health.bundle_hash}</code><code>state epoch {health.state_epoch}</code>
      </section>
      <section className={styles.metrics} aria-label="Operational counters">
        {[ ["Scored", health.counts.scored ?? 0], ["Backlog", health.counts.pending ?? 0],
          ["Quarantined / unscored", `${health.counts.quarantined ?? 0} / ${health.counts.unscored ?? 0}`],
          ["Recent group scoring p95", p95 === null ? "—" : `${p95.toFixed(2)} ms`],
          ["Oldest pending", `${health.oldest_pending_age_ms.toFixed(0)} ms`],
          ["Ordering allowance", `${health.lateness_ms} ms`],
        ].map(([label, value]) => <div key={label}><span>{label}</span><strong>{value}</strong></div>)}
      </section>
      <p className={styles.note}>Labels are unknown. These are operational counters; anomaly scores are uncalibrated ranks.
        Latency summary covers the last {events.length} displayed events, including feature construction per timestamp group.</p>
    </>}
    <div className={styles.columns}>
      <section className={styles.panel}><h2>Event feed <small>Latest 200 decisions</small></h2>
        {!events.length ? <p>No scored events received.</p> : <div className={styles.scroll}><table>
          <thead><tr><th>Sequence</th><th>Source → destination</th><th>Score / threshold</th><th>Decision</th></tr></thead>
          <tbody>{[...events].reverse().map((row) => <tr key={row.processing_sequence}>
            <td><button type="button" onClick={() => setSelected(row)}>#{row.processing_sequence}</button></td>
            <td>{row.source_host} → {row.destination_host}</td>
            <td>{row.anomaly_score.toFixed(4)} / {row.threshold.toFixed(4)}</td>
            <td className={row.is_alert ? styles.alert : ""}>{row.is_alert ? "Alert" : "Below threshold"}{row.warm_up ? " · warm-up" : ""}</td>
          </tr>)}</tbody>
        </table></div>}
      </section>
      <section className={styles.panel}><h2>Decision evidence</h2>
        {event ? <><h3>{event.source_host} → {event.destination_host}</h3>
          <dl><dt>Event time</dt><dd>{new Date(event.event_time_us / 1000).toISOString()}</dd>
            <dt>Receive → decision</dt><dd>{event.receive_to_decision_ms.toFixed(2)} ms</dd>
            <dt>Threshold rule</dt><dd>{event.threshold_semantics}</dd>
            <dt>Missing fields</dt><dd>{event.missing_fields.join(", ") || "None"}</dd>
            <dt>Unknown categories</dt><dd>{event.unknown_categories.join(", ") || "None"}</dd>
            <dt>Evidence event IDs</dt><dd>{event.evidence_event_ids.join(" → ")}</dd>
            <dt>Original reference</dt><dd>{event.original_event_ref}</dd></dl>
          <p className={styles.note}>Trails link earlier alert edges. They are context, not attack-path ground truth.</p>
          <pre>{event.original_record ?? "Original record not supplied"}</pre></> : <p>Select a scored event.</p>}
      </section>
    </div>
    <section className={styles.panel}><h2>Recent source/destination graph</h2>
      <svg viewBox="0 0 600 300" role="img" aria-label="Directed graph of the latest twelve scored authentication events" className={styles.graph}>
        <defs><marker id="live-arrow" viewBox="0 0 10 10" refX="20" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="currentColor" /></marker></defs>
        {recent.map((row) => { const from = point(row.source_host), to = point(row.destination_host);
          return <line key={row.event_id} x1={from.x} y1={from.y} x2={to.x} y2={to.y}
            stroke={row.is_alert ? "#f59e7a" : "#64748b"} markerEnd="url(#live-arrow)" />; })}
        {hosts.map((host) => { const p = point(host); return <g key={host}>
          <circle cx={p.x} cy={p.y} r="9" fill="#5eead4" /><text x={p.x} y={p.y + 23} textAnchor="middle">{host}</text>
        </g>; })}
      </svg>
    </section>
  </main>;
}
