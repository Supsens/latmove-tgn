"use client";

import { useEffect, useMemo, useRef } from "react";

import type { EventRecord, PathRecord } from "@/lib/contracts";

export type GraphEvent = Pick<EventRecord, "event_id" | "source" | "destination" | "is_alert">;

interface NetworkGraphProps {
  events: GraphEvent[];
  selectedPath: PathRecord | null;
  selectedEventId: string | null;
  onSelectEvent: (eventId: string) => void;
}

export function NetworkGraph({ events, selectedPath, selectedEventId, onSelectEvent }: NetworkGraphProps) {
  const container = useRef<HTMLDivElement>(null);
  const onSelectRef = useRef(onSelectEvent);
  onSelectRef.current = onSelectEvent;
  const pathIds = useMemo(() => new Set(selectedPath?.event_ids ?? []), [selectedPath]);

  useEffect(() => {
    if (!container.current) return;
    let disposed = false;
    let destroy: () => void = () => undefined;
    void import("cytoscape").then(({ default: cytoscape }) => {
      if (disposed || !container.current) return;
      const nodes = new Map<string, { data: { id: string; label: string } }>();
      const edges = events.map((event) => {
        nodes.set(event.source, { data: { id: event.source, label: event.source } });
        nodes.set(event.destination, { data: { id: event.destination, label: event.destination } });
        return {
          data: {
            id: `event-${event.event_id}`,
            source: event.source,
            target: event.destination,
            eventId: event.event_id,
          },
          classes: [event.is_alert ? "alert" : "", pathIds.has(event.event_id) ? "path" : "", selectedEventId === event.event_id ? "selected" : ""].join(" "),
        };
      });
      const graph = cytoscape({
        container: container.current,
        elements: [...nodes.values(), ...edges],
        layout: { name: "breadthfirst", directed: true, padding: 25, spacingFactor: 1.35 },
        minZoom: 0.55,
        maxZoom: 2,
        style: [
          { selector: "node", style: { "background-color": "#102b3a", "border-color": "#8aa0af", "border-width": 1.5, color: "#dce7ed", label: "data(label)", "font-size": 10, "text-valign": "bottom", "text-margin-y": 7, width: 30, height: 30 } },
          { selector: "edge", style: { width: 1, "line-color": "#38505e", "target-arrow-color": "#38505e", "target-arrow-shape": "triangle", "curve-style": "bezier", opacity: 0.7 } },
          { selector: "edge.alert", style: { "line-color": "#e8a62a", "target-arrow-color": "#e8a62a", opacity: 0.95 } },
          { selector: "edge.path", style: { width: 3, "line-color": "#35c8ff", "target-arrow-color": "#35c8ff", opacity: 1 } },
          { selector: "edge.selected", style: { width: 5, "line-color": "#f5fbff", "target-arrow-color": "#f5fbff" } },
        ],
      });
      graph.on("tap", "edge", (tapEvent) => {
        const eventId = tapEvent.target.data("eventId") as string;
        onSelectRef.current(eventId);
      });
      const resizeObserver = new ResizeObserver(() => { graph.resize(); graph.fit(undefined, 25); });
      resizeObserver.observe(container.current);
      destroy = () => { resizeObserver.disconnect(); graph.destroy(); };
    });
    return () => {
      disposed = true;
      destroy();
    };
  }, [events, pathIds, selectedEventId]);

  if (events.length === 0) {
    return <div className="graph-frame empty-graph">No topology for the selected filters.</div>;
  }
  return <div aria-label="Directional host topology" className="graph-frame" ref={container} />;
}
