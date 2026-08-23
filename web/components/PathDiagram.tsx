"use client";

import type { EventRow, Hop } from "@/lib/types";

function riskColor(r: number, hot: boolean) {
  if (hot) return "var(--alert)";
  if (r >= 0.35) return "#b08968";
  return "var(--ok)";
}

export function PathDiagram({
  path,
  hops,
  recent,
}: {
  path: string[];
  hops: Hop[];
  recent: EventRow[];
}) {
  if (path.length >= 2 && hops.length >= 1) {
    return <AttackPath path={path} hops={hops} />;
  }
  return <RecentStrip recent={recent} />;
}

function AttackPath({ path, hops }: { path: string[]; hops: Hop[] }) {
  const nodes =
    hops.length > 0 ? [hops[0].src, ...hops.map((h) => h.dst)] : path;
  const w = Math.max(640, nodes.length * 140);
  const h = 168;
  const pad = 48;
  const step = (w - pad * 2) / Math.max(nodes.length - 1, 1);
  const y = 78;
  return (
    <div className="h-full overflow-auto p-4">
      <p className="mb-3 font-sans text-[11px] font-medium uppercase tracking-[0.12em] text-stone">
        Reconstructed path · left foothold, right latest hop
      </p>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full min-w-[560px]" role="img" aria-label={nodes.join(" to ")}>
        {hops.map((hop, i) => {
          const x1 = pad + i * step;
          const x2 = pad + (i + 1) * step;
          const hot = hop.risk >= 0.4;
          return (
            <g key={`${hop.src}-${hop.dst}-${i}`}>
              <line x1={x1 + 22} y1={y} x2={x2 - 22} y2={y} stroke={riskColor(hop.risk, hot)} strokeWidth={hot ? 2.5 : 1.25} />
              <polygon
                points={`${x2 - 22},${y} ${x2 - 30},${y - 4} ${x2 - 30},${y + 4}`}
                fill={riskColor(hop.risk, hot)}
              />
              <text x={(x1 + x2) / 2} y={y - 12} textAnchor="middle" fill="var(--ash)" fontFamily="var(--font-geist-mono)" fontSize="11">
                hop {i + 1} · {hop.risk.toFixed(2)}
              </text>
              <text x={(x1 + x2) / 2} y={y + 44} textAnchor="middle" fill="var(--stone)" fontFamily="var(--font-geist-mono)" fontSize="10">
                t={hop.t}
              </text>
            </g>
          );
        })}
        {nodes.map((host, i) => {
          const x = pad + i * step;
          const isEnd = i === 0 || i === nodes.length - 1;
          return (
            <g key={`${host}-${i}`}>
              <circle cx={x} cy={y} r={isEnd ? 16 : 13} fill="var(--surface)" stroke="var(--alert)" strokeWidth={isEnd ? 2 : 1.25} />
              <text x={x} y={y + 4} textAnchor="middle" fill="var(--parchment)" fontFamily="var(--font-geist-mono)" fontSize="10">
                {i + 1}
              </text>
              <text x={x} y={y + 36} textAnchor="middle" fill="var(--parchment)" fontFamily="var(--font-geist-mono)" fontSize="12">
                {host}
              </text>
              {i === 0 && (
                <text x={x} y={y - 28} textAnchor="middle" fill="var(--stone)" fontFamily="var(--font-geist-sans)" fontSize="10">
                  foothold
                </text>
              )}
              {i === nodes.length - 1 && (
                <text x={x} y={y - 28} textAnchor="middle" fill="var(--alert)" fontFamily="var(--font-geist-sans)" fontSize="10">
                  current
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

function RecentStrip({ recent }: { recent: EventRow[] }) {
  const rows = recent.slice(-10);
  if (rows.length === 0) {
    return (
      <div className="flex h-full items-center justify-center p-8 text-center text-[13px] text-stone">
        Replay traffic. Hosts appear here as a short timeline — not a full network map.
        Inject lateral movement to draw a numbered attack path.
      </div>
    );
  }
  return (
    <div className="flex h-full flex-col p-4">
      <p className="mb-3 font-sans text-[11px] font-medium uppercase tracking-[0.12em] text-stone">
        Recent edges (no alert yet)
      </p>
      <ol className="space-y-2 font-mono text-[12px]">
        {rows.map((e, i) => (
          <li key={`${e.t}-${e.src}-${e.dst}-${i}`} className="flex items-center gap-3">
            <span className="w-16 text-stone">{e.t}</span>
            <span className="min-w-0 flex-1 truncate text-parchment">
              {e.src} <span className="text-stone">→</span> {e.dst}
            </span>
            <span className="w-12 text-right" style={{ color: riskColor(e.risk, e.injected) }}>
              {e.risk.toFixed(2)}
            </span>
          </li>
        ))}
      </ol>
    </div>
  );
}
