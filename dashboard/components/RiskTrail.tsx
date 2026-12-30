"use client";

import { useMemo } from "react";

import type { RiskTrail } from "@/lib/contracts";

const WIDTH = 680;
const HEIGHT = 220;
const PAD_LEFT = 44;
const PAD_RIGHT = 12;
const PAD_TOP = 12;
const PAD_BOTTOM = 26;

function xScale(timestamp: number, min: number, span: number): number {
  if (span <= 0) return PAD_LEFT;
  return PAD_LEFT + ((timestamp - min) / span) * (WIDTH - PAD_LEFT - PAD_RIGHT);
}

function yScale(value: number): number {
  return PAD_TOP + (1 - value) * (HEIGHT - PAD_TOP - PAD_BOTTOM);
}

export function RiskTrail({ trail }: { trail: RiskTrail }) {
  const hosts = useMemo(
    () =>
      Object.entries(trail.hosts)
        .filter(([, record]) => record.risk > 0)
        .sort(([, a], [, b]) => b.risk - a.risk)
        .slice(0, 8),
    [trail],
  );

  if (!trail.supported) {
    return (
      <section aria-label="Risk trail">
        <h2>Taint trail</h2>
        <p>
          This model does not expose a past-only risk signal. Taint trails are a
          STAR-TGN (RPS) artifact; every other scorer reports scores only.
        </p>
      </section>
    );
  }

  if (trail.events.length === 0) {
    return (
      <section aria-label="Risk trail">
        <h2>Taint trail</h2>
        <p>No test events were recorded for this run.</p>
      </section>
    );
  }

  const stamps = trail.events.map((event) => event.timestamp);
  const min = Math.min(...stamps);
  const span = Math.max(...stamps) - min;
  const points = (pick: (event: (typeof trail.events)[number]) => number): string =>
    trail.events
      .map((event) => `${xScale(event.timestamp, min, span).toFixed(1)},${yScale(pick(event)).toFixed(1)}`)
      .join(" ");

  return (
    <section aria-label="Risk trail">
      <h2>Taint trail (past-only RPS signal at score time)</h2>
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" aria-label="Destination and source taint over time">
        {[0, 0.5, 1].map((tick) => (
          <g key={tick}>
            <line
              x1={PAD_LEFT}
              x2={WIDTH - PAD_RIGHT}
              y1={yScale(tick)}
              y2={yScale(tick)}
              stroke="#d6d3d1"
              strokeWidth={1}
            />
            <text x={PAD_LEFT - 6} y={yScale(tick) + 4} fontSize={10} textAnchor="end" fill="#57534e">
              {tick.toFixed(1)}
            </text>
          </g>
        ))}
        <polyline points={points((event) => event.source_risk)} fill="none" stroke="#0e7490" strokeWidth={1.5} />
        <polyline points={points((event) => event.destination_risk)} fill="none" stroke="#b91c1c" strokeWidth={2} />
        {trail.events
          .filter((event) => event.novelty >= 1)
          .map((event) => (
            <circle
              key={event.event_id}
              cx={xScale(event.timestamp, min, span)}
              cy={yScale(event.destination_risk)}
              r={3}
              fill="none"
              stroke="#b91c1c"
              strokeWidth={1.5}
            >
              <title>{`First contact ${event.source} → ${event.destination}`}</title>
            </circle>
          ))}
        <text x={WIDTH - PAD_RIGHT} y={HEIGHT - 8} fontSize={10} textAnchor="end" fill="#57534e">
          test time →
        </text>
      </svg>
      <p>
        <span style={{ color: "#b91c1c" }}>■ destination taint</span>
        {" · "}
        <span style={{ color: "#0e7490" }}>■ source taint</span>
        {" · ○ first-contact edge (novelty seed)"}
      </p>
      {hosts.length > 0 && (
        <article aria-label="Most tainted hosts">
          <h3>Most tainted hosts at end of replay</h3>
          <ul>
            {hosts.map(([host, record]) => (
              <li key={host}>
                <strong>{host}</strong> — taint {(record.risk * 100).toFixed(1)}%
                {record.updated_at !== null && record.updated_at !== undefined
                  ? ` (last touched t=${record.updated_at})`
                  : ""}
              </li>
            ))}
          </ul>
        </article>
      )}
    </section>
  );
}
