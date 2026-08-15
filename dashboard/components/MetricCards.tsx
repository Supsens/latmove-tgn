import type { RunSummary } from "@/lib/contracts";
import { formatDuration, formatRatio, metricNumber } from "@/lib/time";

interface MetricCardsProps {
  summary: RunSummary;
  live?: {
    seen: number;
    alerts: number;
    tp: number;
    fp: number;
    fn: number;
    precision: number;
    recall: number;
    f1: number;
  };
}

function available(value: number | null, formatter: (value: number) => string): string {
  return value === null ? "Unavailable" : formatter(value);
}

export function MetricCards({ summary, live }: MetricCardsProps) {
  const f1 = metricNumber(summary.event_metrics, "f1");
  const averagePrecision = metricNumber(summary.event_metrics, "average_precision");
  const precision = metricNumber(summary.event_metrics, "precision");
  const recall = metricNumber(summary.event_metrics, "recall");
  const tp = metricNumber(summary.event_metrics, "tp");
  const fp = metricNumber(summary.event_metrics, "fp");
  const fn = metricNumber(summary.event_metrics, "fn");
  const falseAlerts = metricNumber(summary.event_metrics, "false_alerts_per_million");
  const runtime = metricNumber(summary.timing, "total_seconds");
  const f1IsZero = f1 === 0;
  const metrics = [
    ["Average precision", available(averagePrecision, formatRatio), "ranking quality · primary metric"],
    ["F1 at this budget", available(f1, formatRatio), f1IsZero ? "0 means no true positives at this alert budget" : "thresholded detection"],
    ["Precision / recall", `${available(precision, formatRatio)} / ${available(recall, formatRatio)}`, "alert quality vs coverage"],
    ["True / false / missed", `${available(tp, String)} / ${available(fp, String)} / ${available(fn, String)}`, "TP / FP / FN on test events"],
    ["False alerts / 1M", available(falseAlerts, (value) => value.toLocaleString("en-US", { maximumFractionDigits: 1 })), "label-0 denominator"],
    ["Runtime", available(runtime, (value) => (value < 1 ? `${value.toFixed(2)}s` : formatDuration(value))), "wall clock for this run"],
  ];
  return (
    <div className="metrics-block">
      <div className="metric-strip" aria-label="Selected run metrics">
        {metrics.map(([label, value, note]) => (
          <div className="metric" key={label}>
            <span>{label}</span>
            <strong>{value}</strong>
            <small>{note}</small>
          </div>
        ))}
      </div>
      {live ? (
        <div className="live-metrics" aria-label="Live stream metrics">
          <span className="live-pill">Live</span>
          <p>
            Seen {live.seen.toLocaleString()} events · {live.alerts} alerts ·
            TP {live.tp} · FP {live.fp} · missed {live.fn} ·
            live F1 {formatRatio(live.f1)} · precision {formatRatio(live.precision)} ·
            recall {formatRatio(live.recall)}
          </p>
        </div>
      ) : null}
    </div>
  );
}
