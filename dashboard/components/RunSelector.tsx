import type { RunInfo } from "@/lib/contracts";

interface RunSelectorProps {
  runs: RunInfo[];
  value: string;
  onChange: (runId: string) => void;
}

export function RunSelector({ runs, value, onChange }: RunSelectorProps) {
  return (
    <label className="run-selector">
      <span>Run</span>
      <select aria-label="Research run" value={value} onChange={(event) => onChange(event.target.value)}>
        {runs.map((run) => (
          <option key={run.run_id} value={run.run_id}>
            {run.model_name} · seed {run.seed} · target {run.configured_alert_budget_per_million}
          </option>
        ))}
      </select>
    </label>
  );
}
