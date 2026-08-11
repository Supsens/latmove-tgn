import type { EventRecord } from "@/lib/contracts";
import { formatDuration, formatScore } from "@/lib/time";

interface AlertTableProps {
  events: EventRecord[];
  selectedEventId: string | null;
  onSelect: (eventId: string) => void;
}

export function AlertTable({ events, selectedEventId, onSelect }: AlertTableProps) {
  return (
    <div className="alert-table-wrap">
      <table className="alert-table">
        <thead><tr><th>Relative time</th><th>Source → destination</th><th>Score</th><th>Event ID</th></tr></thead>
        <tbody>
          {events.slice(0, 100).map((event) => (
            <tr className={event.event_id === selectedEventId ? "selected-row" : undefined} key={event.event_id}>
              <td><button onClick={() => onSelect(event.event_id)} type="button">{formatDuration(event.timestamp_seconds)}</button></td>
              <td>{event.source} → {event.destination}</td>
              <td className={event.is_alert ? "alert-score" : undefined}>{formatScore(event.anomaly_score)}</td>
              <td>{event.event_id}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {events.length === 0 ? <div className="empty-inline">No alerts match these filters.</div> : null}
    </div>
  );
}
