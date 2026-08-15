"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ComparisonRow } from "@/lib/contracts";

interface ResultChartsProps {
  rows: ComparisonRow[];
}

export function ResultCharts({ rows }: ResultChartsProps) {
  const data = rows.map((row) => ({
    model: row.model_name,
    ap: Number(row.average_precision_mean),
    f1: Number(row.f1_mean),
    runtime: Number(row.runtime_seconds_mean),
    memory: Number(row.memory_delta_mb_mean),
  }));
  return (
    <div className="charts-band">
      <section>
        <header><h3>Ranking quality</h3><span>Average precision across seeds (F1 is often 0 at tight budgets)</span></header>
        <div className="chart-frame">
          <ResponsiveContainer width="100%" height="100%" minHeight={180} minWidth={0}>
            <BarChart data={data} margin={{ top: 15, right: 12, bottom: 12, left: 0 }}>
              <CartesianGrid stroke="#213341" strokeDasharray="3 4" vertical={false} />
              <XAxis dataKey="model" stroke="#8193a1" tick={{ fontSize: 11 }} />
              <YAxis domain={[0, "auto"]} stroke="#8193a1" tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={{ background: "#0b1923", border: "1px solid #2b4252" }} />
              <Legend />
              <Bar dataKey="ap" name="AP" fill="#35c8ff" radius={4} />
              <Bar dataKey="f1" name="F1" fill="#e8a62a" radius={4} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
      <section>
        <header><h3>Runtime & memory</h3><span>Per-run resource cost</span></header>
        <div className="chart-frame">
          <ResponsiveContainer width="100%" height="100%" minHeight={180} minWidth={0}>
            <LineChart data={data} margin={{ top: 15, right: 12, bottom: 12, left: 0 }}>
              <CartesianGrid stroke="#213341" strokeDasharray="3 4" vertical={false} />
              <XAxis dataKey="model" stroke="#8193a1" tick={{ fontSize: 11 }} />
              <YAxis yAxisId="left" stroke="#8193a1" tick={{ fontSize: 11 }} />
              <YAxis yAxisId="right" orientation="right" stroke="#e8a62a" tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={{ background: "#0b1923", border: "1px solid #2b4252" }} />
              <Legend />
              <Line yAxisId="left" dataKey="runtime" name="Runtime (s)" stroke="#35c8ff" strokeWidth={2} dot={false} />
              <Line yAxisId="right" dataKey="memory" name="Memory (MB)" stroke="#e8a62a" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}
