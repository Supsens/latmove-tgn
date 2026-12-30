import type { EventRecord } from "@/lib/contracts";
import { formatDuration } from "@/lib/time";

interface EventTimelineProps {
  events: EventRecord[];
  currentEventId: string | null;
  onSelect: (eventId: string) => void;
}

export function EventTimeline({ events, currentEventId, onSelect }: EventTimelineProps) {
  if (events.length === 0) {
    return <div className="empty-inline">No events in this half-open time window.</div>;
  }
  const start = events[0].timestamp_seconds;
  const end = events.at(-1)?.timestamp_seconds ?? start + 1;
  const span = Math.max(1, end - start);
  return (
    <div className="timeline" aria-label="Relative event timeline">
      <div className="timeline-axis">
        {events.map((event) => {
          const position = ((event.timestamp_seconds - start) / span) * 100;
          return (
            <button
              aria-label={`Event ${event.event_id} at ${formatDuration(event.timestamp_seconds)}`}
              className={`timeline-point ${event.is_alert ? "alert" : ""} ${event.event_id === currentEventId ? "current" : ""}`}
              key={event.event_id}
              onClick={() => onSelect(event.event_id)}
              style={{ left: `${position}%` }}
              title={`${event.source} → ${event.destination}`}
              type="button"
            />
          );
        })}
      </div>
      <div className="timeline-labels"><span>{formatDuration(start)}</span><span>{formatDuration(end)}</span></div>
    </div>
  );
}
