import type { EventRecord, PathRecord } from "@/lib/contracts";
import { formatDuration, formatScore } from "@/lib/time";

interface EvidencePanelProps {
  event: EventRecord | null;
  path: PathRecord | null;
}

export function EvidencePanel({ event, path }: EvidencePanelProps) {
  if (!event) {
    return (
      <aside aria-label="Event evidence" className="evidence-panel">
        <h3>Evidence</h3>
        <div className="evidence-empty">Select an alert or an ordered path edge to inspect exact saved values.</div>
      </aside>
    );
  }
  const pathIndex = path?.event_ids.indexOf(event.event_id) ?? -1;
  return (
    <aside aria-label="Event evidence" className="evidence-panel">
      <h3>Evidence <span>event {event.event_id}</span></h3>
      <dl>
        <dt>Relative time</dt><dd>{formatDuration(event.timestamp_seconds)}</dd>
        <dt>Anomaly score</dt><dd>{formatScore(event.anomaly_score)}</dd>
        <dt>Threshold</dt><dd>{formatScore(event.threshold)}</dd>
        <dt>Decision</dt><dd className={event.is_alert ? "alert-score" : undefined}>{event.is_alert ? "Alert" : "Below threshold"}</dd>
        <dt>Source</dt><dd>{event.source}</dd>
        <dt>Destination</dt><dd>{event.destination}</dd>
        <dt>Ground-truth label</dt><dd>{event.label === 1 ? "Published red-team event" : "Label-0 / unlabelled (not confirmed benign)"}</dd>
        <dt>Reconstructed sequence</dt><dd>{pathIndex >= 0 ? `Hop ${pathIndex + 1} of ${path?.edges.length}` : "Not in selected sequence"}</dd>
      </dl>
    </aside>
  );
}
