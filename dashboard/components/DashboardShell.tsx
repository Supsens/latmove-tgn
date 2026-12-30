"use client";

import { useQuery } from "@tanstack/react-query";
import { Cpu, Database, FlaskConical, Radio, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { AlertTable } from "@/components/AlertTable";
import { ComparisonTable } from "@/components/ComparisonTable";
import { EventTimeline } from "@/components/EventTimeline";
import { EvidencePanel } from "@/components/EvidencePanel";
import { MetricCards } from "@/components/MetricCards";
import { NetworkGraph } from "@/components/NetworkGraph";
import { ReplayControls } from "@/components/ReplayControls";
import { ResultCharts } from "@/components/ResultCharts";
import { RunSelector } from "@/components/RunSelector";
import {
  ArtifactContractError,
  getAlertEvents,
  getComparison,
  getPaths,
  getRuntime,
  getRuns,
  getSummary,
  streamUrl,
} from "@/lib/api";
import { eventRecordSchema, type EventRecord } from "@/lib/contracts";
import { comparisonRowsForRun, inspectionRunForModel } from "@/lib/selection";
import { liveEventMetrics } from "@/lib/time";

interface DashboardShellProps {
  initialRunId?: string;
}

export function DashboardShell({ initialRunId }: DashboardShellProps) {
  const runsQuery = useQuery({ queryKey: ["runs"], queryFn: getRuns, refetchInterval: 5_000 });
  const comparisonQuery = useQuery({ queryKey: ["comparison"], queryFn: getComparison, refetchInterval: 5_000 });
  const runtimeQuery = useQuery({ queryKey: ["runtime"], queryFn: getRuntime, refetchInterval: 10_000 });
  const [runId, setRunId] = useState(initialRunId ?? "");
  const [selectedEventId, setSelectedEventId] = useState<string | null>(null);
  const [selectedPathId, setSelectedPathId] = useState<string | null>(null);
  const [hostFilter, setHostFilter] = useState("");
  const [minimumRisk, setMinimumRisk] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [live, setLive] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [cursor, setCursor] = useState(0);
  const [streamedEvents, setStreamedEvents] = useState<EventRecord[]>([]);
  const [streamComplete, setStreamComplete] = useState(false);
  const replayRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (runId || !runsQuery.data?.length) return;
    const preferred =
      runsQuery.data.find((run) => run.configured_alert_budget_per_million >= 1000 && run.model_name === "tgn")
      ?? runsQuery.data.find((run) => run.configured_alert_budget_per_million >= 1000)
      ?? runsQuery.data[0];
    setRunId(preferred.run_id);
  }, [runId, runsQuery.data]);
  const selectedRun = runsQuery.data?.find((run) => run.run_id === runId);

  const summaryQuery = useQuery({ queryKey: ["summary", runId], queryFn: () => getSummary(runId), enabled: Boolean(runId), refetchInterval: 5_000 });
  const eventsQuery = useQuery({ queryKey: ["alert-events", runId, 2_000], queryFn: () => getAlertEvents(runId, 2_000), enabled: Boolean(runId) });
  const pathsQuery = useQuery({ queryKey: ["paths", runId], queryFn: () => getPaths(runId), enabled: Boolean(runId) });

  useEffect(() => {
    if (!live || !runId) {
      setStreamedEvents([]);
      setStreamComplete(false);
      return;
    }
    setStreamedEvents([]);
    setStreamComplete(false);
    const source = new EventSource(streamUrl(runId, 500));
    source.onmessage = (message) => {
      const parsed = eventRecordSchema.safeParse(JSON.parse(message.data) as unknown);
      if (!parsed.success) return;
      setStreamedEvents((current) => [...current, parsed.data]);
    };
    source.addEventListener("done", () => {
      setStreamComplete(true);
      source.close();
    });
    source.onerror = () => {
      setStreamComplete(true);
      source.close();
    };
    return () => source.close();
  }, [live, runId]);

  const sourceEvents = streamedEvents.length ? streamedEvents : (eventsQuery.data ?? []);
  const selectedPath = pathsQuery.data?.find((path) => path.path_id === selectedPathId) ?? pathsQuery.data?.[0] ?? null;
  useEffect(() => {
    if (!selectedPathId && pathsQuery.data?.length) setSelectedPathId(pathsQuery.data[0].path_id);
  }, [pathsQuery.data, selectedPathId]);

  const filteredEvents = useMemo(() => sourceEvents.filter((event) => {
    const matchesHost = !hostFilter || event.source.toLowerCase().includes(hostFilter.toLowerCase()) || event.destination.toLowerCase().includes(hostFilter.toLowerCase());
    return matchesHost && event.anomaly_score >= minimumRisk;
  }), [sourceEvents, hostFilter, minimumRisk]);

  useEffect(() => {
    if (!live || streamedEvents.length === 0) return;
    const latest = streamedEvents[streamedEvents.length - 1];
    const index = filteredEvents.findIndex((event) => event.event_id === latest.event_id);
    setCursor(index >= 0 ? index : Math.max(0, filteredEvents.length - 1));
    setSelectedEventId(latest.event_id);
  }, [filteredEvents, live, streamedEvents]);

  useEffect(() => {
    if (!playing || live || filteredEvents.length === 0) return;
    const timer = window.setInterval(() => {
      setCursor((current) => {
        const next = current + 1;
        if (next >= filteredEvents.length) {
          setPlaying(false);
          return Math.max(0, filteredEvents.length - 1);
        }
        setSelectedEventId(filteredEvents[next].event_id);
        return next;
      });
    }, 900 / speed);
    return () => window.clearInterval(timer);
  }, [filteredEvents, live, playing, speed]);

  const revealedEvents = live ? filteredEvents : filteredEvents.slice(0, Math.max(1, cursor + 1));
  const selectedEvent = filteredEvents.find((event) => event.event_id === selectedEventId) ?? filteredEvents[Math.max(0, cursor)] ?? null;
  const liveStats = liveEventMetrics(revealedEvents);
  const errors = [runsQuery.error, comparisonQuery.error, summaryQuery.error, eventsQuery.error, pathsQuery.error].filter(Boolean);
  const loading = runsQuery.isLoading || comparisonQuery.isLoading || (runId && (summaryQuery.isLoading || eventsQuery.isLoading || pathsQuery.isLoading));

  if (loading) return <StateScreen title="Loading saved research artifacts" detail="Validating runs, scores, and path contracts…" />;
  if (errors.length) {
    const corrupt = errors.some((error) => error instanceof ArtifactContractError);
    return <StateScreen title={corrupt ? "Corrupt or incompatible artifact" : "Research API unavailable"} detail={corrupt ? "A saved run failed strict score, time, identifier, or path validation." : "Start the local FastAPI service, then retry this page."} />;
  }
  if (!runsQuery.data?.length || !comparisonQuery.data?.length || !summaryQuery.data) {
    return <StateScreen title="No completed research runs" detail="Run the experiment command to create immutable artifacts and rebuild results." />;
  }

  const visibleRows = selectedRun
    ? comparisonRowsForRun(comparisonQuery.data, selectedRun)
    : [];
  const inspectableModels = new Set(
    visibleRows
      .filter((row) => selectedRun && inspectionRunForModel(
        runsQuery.data,
        selectedRun,
        row.model_name,
      ))
      .map((row) => row.model_name),
  );
  const inspectModel = (modelName: string) => {
    if (!selectedRun) return;
    const target = inspectionRunForModel(runsQuery.data, selectedRun, modelName);
    if (!target) return;
    setRunId(target.run_id);
    setSelectedEventId(null);
    setSelectedPathId(null);
    setCursor(0);
    setPlaying(false);
  };
  const resetReplay = () => {
    setPlaying(false);
    setCursor(0);
    setSelectedEventId(filteredEvents[0]?.event_id ?? null);
  };
  const gpuLabel = runtimeQuery.data?.cuda_available
    ? runtimeQuery.data.cuda_device_name ?? "CUDA GPU"
    : "CPU";

  return (
    <main>
      <header className="app-header">
        <div className="brand">Temporal Lateral Movement Lab</div>
        <nav aria-label="Dashboard sections">
          <a className="header-link" href="/">Live demo</a>
          <a className="header-link" href="/hybrid">Hybrid lab</a>
          <button onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })} type="button">Results</button>
          <button onClick={() => replayRef.current?.scrollIntoView({ behavior: "smooth" })} type="button">Replay</button>
        </nav>
        <RunSelector runs={runsQuery.data} value={runId} onChange={(value) => { setRunId(value); setSelectedEventId(null); setSelectedPathId(null); }} />
        <div className="header-status">
          <div className={`artifact-status ${live ? "live" : ""}`}>
            <span />
            {live ? (streamComplete && streamedEvents.length === 0 ? "Live fallback · saved alerts" : "Live stream") : "Saved artifacts"}
          </div>
          <div className="artifact-status gpu"><Cpu size={14} />{gpuLabel}</div>
        </div>
      </header>

      <section className="results-section">
        <div className="provenance-band">
          <div><Database size={17} /><strong>LANL event detection</strong><span>{summaryQuery.data.dataset_name}</span><span>hash {summaryQuery.data.dataset_hash.slice(0, 10)}</span></div>
          <div><FlaskConical size={17} /><strong>Unvalidated reconstructed alert paths</strong><span>LANL has no complete path truth · {summaryQuery.data.path_count} exploratory sequences</span></div>
          <div className="budget-context">Validation alert target <strong>{summaryQuery.data.configured_alert_budget_per_million.toLocaleString()} / 1M</strong></div>
        </div>
        <p className="metric-help">
          Average precision is the ranking metric. F1 can be exactly 0 when a tight alert budget catches no published red-team events.
          That is a real result, not a blank dashboard.
        </p>
        <MetricCards summary={summaryQuery.data} live={liveStats} />
        <div className="section-title"><div><h1>Model comparison</h1><p>Mean ± standard deviation across configured seeds; validation-selected threshold.</p></div><span>{visibleRows.length} model configurations</span></div>
        <ComparisonTable rows={visibleRows} selectedModel={selectedRun?.model_name ?? ""} inspectableModels={inspectableModels} onSelectModel={inspectModel} />
        <ResultCharts rows={visibleRows} />
      </section>

      <section className="replay-section" ref={replayRef}>
        <div className="section-title replay-heading">
          <div><h2>Alert-path replay</h2><p>Bounded alert evidence in LANL-relative time; reconstructed sequences are exploratory, not measured controlled results.</p></div>
          <div className="replay-actions">
            <button
              aria-pressed={live}
              className={`live-toggle ${live ? "on" : ""}`}
              onClick={() => setLive((current) => !current)}
              type="button"
            >
              <Radio size={14} /> {live ? "Live on" : "Live off"}
            </button>
            <div className="validation-note"><ShieldCheck size={16} />Immutable run validated</div>
          </div>
        </div>
        <div className="timeline-toolbar">
          <EventTimeline events={filteredEvents} currentEventId={selectedEvent?.event_id ?? null} onSelect={setSelectedEventId} />
          <ReplayControls playing={playing} speed={speed} onPlayingChange={(value) => { setLive(false); setPlaying(value); }} onReset={resetReplay} onSpeedChange={setSpeed} />
          <label className="filter-field"><span>Host filter</span><input aria-label="Host filter" onChange={(event) => setHostFilter(event.target.value)} placeholder="All hosts" value={hostFilter} /></label>
          <label className="filter-field"><span>Minimum risk</span><input aria-label="Minimum risk" max={1} min={0} onChange={(event) => setMinimumRisk(Number(event.target.value))} step={0.05} type="number" value={minimumRisk} /></label>
        </div>
        {summaryQuery.data.alert_count > (eventsQuery.data?.length ?? 0) ? (
          <p className="replay-truncation-note" role="note">
            Showing the first {(eventsQuery.data?.length ?? 0).toLocaleString()} of {summaryQuery.data.alert_count.toLocaleString()} alerts in deterministic time order. Later reconstructed path evidence may be outside this bounded fetch.
          </p>
        ) : null}
        <div className="replay-workspace">
          <aside className="scenario-rail">
            <div><h3>Unvalidated reconstructed alert paths</h3><p>LANL has no complete path truth; these ordered alert sequences are exploratory.</p>{pathsQuery.data?.length ? pathsQuery.data.map((path) => <button aria-pressed={path.path_id === selectedPath?.path_id} key={path.path_id} onClick={() => setSelectedPathId(path.path_id)} type="button"><span>{path.path_id}</span><strong>{Math.round(path.score * 100)}%</strong></button>) : <p>No reconstructed alert sequence meets the configured path rules.</p>}</div>
            <div><h3>LANL event results</h3><p>{summaryQuery.data.alert_count.toLocaleString()} alerts from {summaryQuery.data.event_count.toLocaleString()} evaluated events.</p></div>
          </aside>
          <NetworkGraph events={filteredEvents} selectedPath={selectedPath} selectedEventId={selectedEvent?.event_id ?? null} onSelectEvent={setSelectedEventId} />
          <AlertTable events={filteredEvents.filter((event) => event.is_alert)} selectedEventId={selectedEvent?.event_id ?? null} onSelect={setSelectedEventId} />
          <EvidencePanel event={selectedEvent} path={selectedPath} />
        </div>
      </section>
    </main>
  );
}

function StateScreen({ title, detail }: { title: string; detail: string }) {
  return <main className="state-screen"><div className="state-mark" /><h1>{title}</h1><p>{detail}</p><button onClick={() => window.location.reload()} type="button">Retry</button></main>;
}
