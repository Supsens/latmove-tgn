import type { ComparisonRow } from "@/lib/contracts";
import { formatScore } from "@/lib/time";

interface ComparisonTableProps {
  rows: ComparisonRow[];
  selectedModel: string;
  inspectableModels: ReadonlySet<string>;
  onSelectModel: (modelName: string) => void;
}

function percent(mean: string, deviation: string): string {
  return `${formatScore(Number(mean))} ± ${formatScore(Number(deviation))}`;
}

export function ComparisonTable({ rows, selectedModel, inspectableModels, onSelectModel }: ComparisonTableProps) {
  return (
    <div className="table-scroll" tabIndex={0} aria-label="Scrollable model comparison">
      <table className="comparison-table">
        <thead>
          <tr>
            <th>Model</th>
            <th>F1 ↑</th>
            <th>Average precision ↑</th>
            <th>False alerts per million label-0 test events ↓</th>
            <th>Runtime ↓</th>
            <th>Memory Δ</th>
            <th>Seeds</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const selected = row.model_name === selectedModel;
            const inspectable = inspectableModels.has(row.model_name);
            const seeds = (JSON.parse(row.seeds) as number[]).join(", ");
            return (
              <tr className={selected ? "selected-row" : undefined} key={`${row.model_name}-${row.alert_budget_per_million}`}>
                <td>
                  <button
                    className="model-button"
                    aria-label={inspectable ? `Inspect ${row.model_name}` : `No ${row.model_name} run for selected seed`}
                    aria-pressed={selected}
                    disabled={!inspectable}
                    onClick={() => onSelectModel(row.model_name)}
                    title={inspectable ? undefined : "No immutable run exists for this model at the selected seed, dataset, and budget."}
                    type="button"
                  >
                    <span className="selection-dot" />
                    {row.model_name}
                  </button>
                </td>
                <td>{percent(row.f1_mean, row.f1_std)}</td>
                <td>{percent(row.average_precision_mean, row.average_precision_std)}</td>
                <td>{Number(row.false_alerts_mean).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} ± {Number(row.false_alerts_std).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 })}</td>
                <td>{Number(row.runtime_seconds_mean).toFixed(2)}s</td>
                <td>{Number(row.memory_delta_mb_mean).toFixed(1)} MB</td>
                <td>{seeds}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
