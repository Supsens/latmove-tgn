import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ComparisonTable } from "@/components/ComparisonTable";
import { comparisonRowSchema } from "@/lib/contracts";

const row = comparisonRowSchema.parse({
  dataset_name: "fixture",
  dataset_hash: "abc",
  model_name: "tgn",
  alert_budget_per_million: "1000",
  configured_alert_budget_per_million: "1000",
  validation_event_count: "100000",
  target_validation_alert_count: "100",
  seed_count: "3",
  seeds: "[42, 43, 44]",
  f1_mean: "0.8",
  f1_std: "0.04",
  average_precision_mean: "0.9",
  average_precision_std: "0.03",
  false_alerts_mean: "10",
  false_alerts_std: "2",
  runtime_seconds_mean: "12",
  runtime_seconds_std: "1",
  memory_delta_mb_mean: "256",
  memory_delta_mb_std: "8",
});

describe("ComparisonTable", () => {
  it("renders measured values, seed variability, and selection", () => {
    const onSelect = vi.fn();
    render(<ComparisonTable rows={[row]} selectedModel="tgn" inspectableModels={new Set(["tgn"])} onSelectModel={onSelect} />);
    expect(screen.getByText("0.8000 ± 0.0400")).toBeInTheDocument();
    expect(screen.getByText("42, 43, 44")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /inspect tgn/i }));
    expect(onSelect).toHaveBeenCalledWith("tgn");
  });

  it("disables inspection when no immutable run exists for the selected seed", () => {
    const onSelect = vi.fn();
    render(<ComparisonTable rows={[row]} selectedModel="" inspectableModels={new Set()} onSelectModel={onSelect} />);

    const button = screen.getByRole("button", { name: /no tgn run for selected seed/i });
    expect(button).toBeDisabled();
    fireEvent.click(button);
    expect(onSelect).not.toHaveBeenCalled();
  });
});
