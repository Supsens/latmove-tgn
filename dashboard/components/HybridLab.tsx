"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { NetworkGraph } from "@/components/NetworkGraph";
import { ReplayControls } from "@/components/ReplayControls";
import { aggregateRuns, getHybridEvents, getHybridEvidence, getHybridPaths, getHybridRuns, modelNames, matchingExpertControl, pathReviewEvents } from "@/lib/hybrid";
import styles from "@/components/HybridLab.module.css";

const score = (value: number | null | undefined) => value == null ? "—" : value.toFixed(4);
const pretty = (name: string) => modelNames[name] ?? name;

export function HybridLab() {
  const runsQuery = useQuery({ queryKey: ["hybrid-runs"], queryFn: getHybridRuns, refetchInterval: 60_000 });
  const [datasetId, setDatasetId] = useState("");
  const [runId, setRunId] = useState("");
  const [alertsOnly, setAlertsOnly] = useState(true);
  const [cursor, setCursor] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const [pathId, setPathId] = useState("");
  const [focusedPathEvent, setFocusedPathEvent] = useState("");
  const runs = runsQuery.data ?? [];
  const datasets = [...new Map(runs.map((run) => [run.dataset_hash, run.dataset_label])).entries()];
  const dataset = datasets.some(([id]) => id === datasetId) ? datasetId : datasets[0]?.[0] ?? "";
  const candidates = useMemo(() => runs.filter((run) => run.dataset_hash === dataset), [runs, dataset]);
  const current = candidates.find((run) => run.run_id === runId)
    ?? candidates.find((run) => run.model_name === "star_tgn_hybrid" && run.seed === 42) ?? candidates[0];
  const selectedId = current?.run_id ?? "";
  const eventsQuery = useQuery({ queryKey: ["hybrid-events", selectedId, alertsOnly], queryFn: () => getHybridEvents(selectedId, alertsOnly), enabled: Boolean(selectedId) });
  const pathsQuery = useQuery({ queryKey: ["hybrid-paths", selectedId], queryFn: () => getHybridPaths(selectedId), enabled: Boolean(selectedId) });
  const events = eventsQuery.data ?? [];
  const selectedPath = pathsQuery.data?.find((path) => path.path_id === pathId) ?? null;
  const streamEvent = events[Math.min(cursor, Math.max(0, events.length - 1))];
  const focusId = selectedPath ? (selectedPath.event_ids.includes(focusedPathEvent) ? focusedPathEvent : selectedPath.event_ids.at(-1)) : streamEvent?.event_id;
  const evidenceQuery = useQuery({ queryKey: ["hybrid-evidence", selectedId, focusId], queryFn: () => getHybridEvidence(selectedId, focusId!), enabled: Boolean(focusId) });
  const selectedEvent = selectedPath ? evidenceQuery.data?.find((event) => event.event_id === focusId) : streamEvent;
  const comparison = aggregateRuns(candidates);
  const matching = current ? matchingExpertControl(candidates, dataset, current.seed) : false;

  useEffect(() => { setCursor(0); setPlaying(false); setPathId(""); setFocusedPathEvent(""); }, [selectedId, alertsOnly]);
  useEffect(() => {
    if (!playing || !events.length) return;
    const timer = window.setInterval(() => setCursor((value) => {
      if (value + 1 >= events.length) { setPlaying(false); return value; }
      return value + 1;
    }), 1000 / speed);
    return () => window.clearInterval(timer);
  }, [playing, speed, events.length]);

  return <main className={styles.lab}>
    <header className={styles.header}>
      <div><span className={styles.kicker}>Temporal Lateral Movement Lab</span><h1>STAR-TGN Hybrid</h1><p>Compare saved experiments and replay the evidence behind each alert.</p></div>
      <nav aria-label="Research navigation"><Link href="/">Live demo</Link><Link href="/research">Legacy results</Link><span>Hybrid research</span></nav>
    </header>
    {runsQuery.isLoading ? <section className={styles.panel}>Loading completed experiments…</section>
      : runsQuery.error ? <section className={styles.panel} role="alert">Could not load verified results. Check the research API and artifact directory.</section>
      : !current ? <section className={styles.panel}><h2>Experiments are still running</h2><p>Completed prediction files will appear here after they are synchronized from AWS. No performance is assumed for unfinished runs.</p></section>
      : <>
        <section className={styles.selectors}>
          <label>Dataset<select aria-label="Hybrid dataset" value={dataset} onChange={(e) => { setDatasetId(e.target.value); setRunId(""); }}>{datasets.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label>
          <label>Inspect run<select aria-label="Hybrid run" value={selectedId} onChange={(e) => setRunId(e.target.value)}>{candidates.map((run) => <option key={run.run_id} value={run.run_id}>{pretty(run.model_name)} · seed {run.seed}</option>)}</select></label>
          <div className={styles.status}><span />Saved predictions verified<br /><small>{current.flow_features ? "Completed-flow context" : "Authentication only"}</small></div>
        </section>
        <p className={styles.notice}>Each dataset has its own comparison. Counts show completed seeds out of five. LANL is an enriched sampled benchmark; alert rates describe that sample. Synthetic experiments are separate from real network evidence.</p>
        <section className={styles.overview} aria-label="Selected run metrics">
          <Metric title="Average precision" value={score(current.metrics.average_precision)} detail="Primary metric · higher is better" />
          <Metric title="Recall at alert budget" value={score(current.metrics.recall)} detail={`${current.configured_alert_budget_per_million.toLocaleString()} alerts / million validation events`} />
          <Metric title="False alerts / million benign" value={current.metrics.false_alerts_per_million.toFixed(1)} detail="Sampled test population" />
          <Metric title="Matching-expert control" value={matching ? "Verified" : "Not applicable"} detail={matching ? "Hybrid and mean share both expert weights" : "Available for the hybrid and its ablations"} />
        </section>
        <div className={styles.layout}>
          <section className={styles.panel}><h2>Comparison</h2><p>AP mean ± standard deviation over available seeds. Supervised XGBoost is reported separately.</p><div className={styles.scroll}><table className={styles.table}><thead><tr><th>Method</th><th>AP</th><th>Seeds</th></tr></thead><tbody>{comparison.map((row) => <tr key={row.model} className={`${row.model === current.model_name ? styles.selected : ""} ${row.supervised ? styles.supervised : ""}`}><td><button onClick={() => setRunId((row.rows.find((r) => r.seed === current.seed) ?? row.rows[0]).run_id)}>{pretty(row.model)}</button></td><td>{row.mean.toFixed(4)} <small>± {row.std.toFixed(4)}</small></td><td>{row.count}/5</td></tr>)}</tbody></table></div></section>
          <section className={styles.panel}><h2>Selected run</h2><dl className={styles.details}><dt>Model</dt><dd>{pretty(current.model_name)}</dd><dt>Seed</dt><dd>{current.seed}</dd><dt>Threshold</dt><dd>{current.threshold_semantics === "strict" ? ">" : "≥"} {score(current.threshold)}</dd><dt>Validation alert rate</dt><dd>{current.achieved_validation_alerts_per_million.toFixed(1)} / million</dd><dt>Replay and artifact export</dt><dd>{current.replay_seconds.toFixed(1)} s</dd><dt>Process memory at completion</dt><dd>{(current.rss_bytes / 2 ** 20).toFixed(1)} MiB</dd><dt>Path ground truth</dt><dd>{current.path_metrics.available ? "Available · synthetic scenario" : "Unavailable"}</dd></dl><details><summary>Protocol and provenance</summary><pre>{JSON.stringify(current.protocol, null, 2)}</pre><p>{current.integrity}</p></details></section>
        </div>
        <section className={styles.panel}>
          <div className={styles.replayTitle}><div><span className={styles.kicker}>Inspect a temporal neighborhood</span><h2>Evidence replay</h2></div>{!selectedPath && <ReplayControls playing={playing} speed={speed} onPlayingChange={setPlaying} onSpeedChange={setSpeed} onReset={() => { setCursor(0); setPlaying(false); }} />}</div>
          <div className={styles.controls}><label><input type="checkbox" checked={alertsOnly} onChange={(e) => setAlertsOnly(e.target.checked)} /> Alerts only</label><label>Suspected path<select aria-label="Suspected path" value={pathId} onChange={(e) => { setPathId(e.target.value); setPlaying(false); const path = pathsQuery.data?.find((p) => p.path_id === e.target.value); setFocusedPathEvent(path?.event_ids.at(-1) ?? ""); }}><option value="">All visible events</option>{pathsQuery.data?.map((path) => <option key={path.path_id} value={path.path_id}>{path.nodes.join(" → ")}</option>)}</select></label><span>{events.length} loaded · up to 2,000 stream events · full saved paths</span></div>
          {(eventsQuery.error || evidenceQuery.error || pathsQuery.error) && <p role="alert">Some saved evidence could not be loaded or verified.</p>}
          {eventsQuery.isLoading ? <p>Loading event evidence…</p> : !events.length && !selectedPath ? <p>No events match this view. Clear “Alerts only” to inspect the observed stream.</p> : <>
            {!selectedPath && <label className={styles.slider}>Replay position {cursor + 1} of {events.length}<input aria-label="Hybrid replay position" type="range" min={0} max={Math.max(0, events.length - 1)} value={cursor} onChange={(e) => { setCursor(Number(e.target.value)); setPlaying(false); }} /></label>}
            <div className={styles.layout}>
              <div><NetworkGraph events={selectedPath ? pathReviewEvents(selectedPath) : (evidenceQuery.data ?? events.slice(0, cursor + 1)).slice(-100)} selectedPath={selectedPath} selectedEventId={selectedEvent?.event_id ?? null} onSelectEvent={(id) => { if (selectedPath) setFocusedPathEvent(id); else { const index = events.findIndex((e) => e.event_id === id); if (index >= 0) setCursor(index); } }} /><p>{selectedPath ? `Full path review across ${selectedPath.edges[0].timestamp_seconds}–${selectedPath.edges.at(-1)?.timestamp_seconds} s. Select any edge for its own earlier supporting evidence. The graph spans the whole path, including events later than the focused edge.` : "Up to 100 related events shown. Context contains earlier interactions and the selected event."} A reconstructed path is a hypothesis for review.</p></div>
              {selectedEvent && <div><h3>{selectedEvent.source} → {selectedEvent.destination}</h3><p>Event {selectedEvent.event_id} · {selectedEvent.timestamp_seconds.toLocaleString()} s</p><dl className={styles.details}><dt>Final anomaly score</dt><dd>{score(selectedEvent.anomaly_score)}</dd><dt>Graph expert</dt><dd>{score(selectedEvent.graph_score)}</dd><dt>Sequence expert</dt><dd>{score(selectedEvent.sequence_score)}</dd><dt>Graph weight</dt><dd>{score(selectedEvent.gate)}</dd><dt>Source / destination risk</dt><dd>{score(selectedEvent.source_risk)} / {score(selectedEvent.destination_risk)}</dd><dt>New risk evidence</dt><dd>{score(selectedEvent.risk_evidence)}</dd><dt>Flow coverage (30 min)</dt><dd>{!current.flow_features ? "No flow input" : selectedEvent.flow_coverage ? "Matched completed flows" : "No matching completed flow"}</dd><dt>Ground-truth label</dt><dd>{selectedEvent.label ? "Known attack" : "Not labelled as attack"}</dd></dl>{selectedEvent.gate != null && <p className={styles.equation}>{score(selectedEvent.gate)} × graph + {score(1 - selectedEvent.gate)} × sequence</p>}</div>}
            </div>
            <h3>Supporting events</h3><div className={styles.scroll}><table className={styles.table}><thead><tr><th>Time (s)</th><th>Source → destination</th><th>Score</th><th>Decision</th></tr></thead><tbody>{evidenceQuery.data?.map((event) => <tr key={event.event_id} className={event.event_id === selectedEvent?.event_id ? styles.selected : ""}><td>{event.timestamp_seconds}</td><td>{event.source} → {event.destination}</td><td>{score(event.anomaly_score)}</td><td>{event.is_alert ? "Alert" : "Observed"}</td></tr>)}</tbody></table></div>
          </>}
        </section>
      </>}
  </main>;
}

function Metric({ title, value, detail }: { title: string; value: string; detail: string }) {
  return <div><span>{title}</span><strong>{value}</strong><small>{detail}</small></div>;
}
