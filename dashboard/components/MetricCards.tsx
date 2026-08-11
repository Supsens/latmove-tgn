import type { RunSummary } from "@/lib/contracts";
import { formatDuration, formatScore, metricNumber } from "@/lib/time";

interface MetricCardsProps {
  summary: RunSummary;
}

function available(value: number | null, formatter: (value: number) => string): string {
  return value === null ? "Unavailable" : formatter(value);
}

export function MetricCards({ summary }: MetricCardsProps) {
  const f1 = metricNumber(summary.event_metrics, "f1");
  const averagePrecision = metricNumber(summary.event_metrics, "average_precision");
  const falseAlerts = metricNumber(summary.event_metrics, "false_alerts_per_million");
  const runtime = metricNumber(summary.timing, "total_seconds");
  const metrics = [
    ["F1", available(f1, formatScore), "higher is better"],
    ["Average precision", available(averagePrecision, formatScore), "ranking quality"],
    ["False alerts per million label-0 test events", available(falseAlerts, (value) => value.toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })), "unlabelled denominator"],
    ["Runtime / run", available(runtime, (value) => value < 1 ? `${value.toFixed(2)}s` : formatDuration(value)), "wall clock"],
  ];
  return (
    <div className="metric-strip" aria-label="Selected run metrics">
      {metrics.map(([label, value, note]) => (
        <div className="metric" key={label}>
          <span>{label}</span>
          <strong>{value}</strong>
          <small>{note}</small>
        </div>
      ))}
    </div>
  );
}
