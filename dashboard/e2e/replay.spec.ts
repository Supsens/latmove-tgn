import { expect, test, type Page } from "@playwright/test";

const runs = [
  { run_id: "tgn-s42", dataset_name: "lanl", dataset_hash: "abc123456789", model_name: "tgn", seed: 42, alert_budget_per_million: 1000, configured_alert_budget_per_million: 1000, validation_event_count: 100000, target_validation_alert_count: 100, achieved_validation_alert_count: 100, achieved_validation_alerts_per_million: 1000, threshold_semantics: "inclusive", event_count: 3, alert_count: 2, path_count: 1 },
  { run_id: "graphsage-s42", dataset_name: "lanl", dataset_hash: "abc123456789", model_name: "graphsage", seed: 42, alert_budget_per_million: 1000, configured_alert_budget_per_million: 1000, validation_event_count: 100000, target_validation_alert_count: 100, achieved_validation_alert_count: 100, achieved_validation_alerts_per_million: 1000, threshold_semantics: "inclusive", event_count: 3, alert_count: 2, path_count: 1 },
];

const comparison = [
  { dataset_name: "lanl", dataset_hash: "abc123456789", model_name: "tgn", alert_budget_per_million: "1000", configured_alert_budget_per_million: "1000", validation_event_count: "100000", target_validation_alert_count: "100", seed_count: "3", seeds: "[42, 43, 44]", f1_mean: "0.8", f1_std: "0.04", average_precision_mean: "0.9", average_precision_std: "0.03", false_alerts_mean: "10", false_alerts_std: "2", runtime_seconds_mean: "12", runtime_seconds_std: "1", memory_delta_mb_mean: "256", memory_delta_mb_std: "8" },
  { dataset_name: "lanl", dataset_hash: "abc123456789", model_name: "graphsage", alert_budget_per_million: "1000", configured_alert_budget_per_million: "1000", validation_event_count: "100000", target_validation_alert_count: "100", seed_count: "3", seeds: "[42, 43, 44]", f1_mean: "0.7", f1_std: "0.05", average_precision_mean: "0.75", average_precision_std: "0.04", false_alerts_mean: "20", false_alerts_std: "3", runtime_seconds_mean: "9", runtime_seconds_std: "1", memory_delta_mb_mean: "180", memory_delta_mb_std: "7" },
];

const events = [
  { event_id: "e1", timestamp_seconds: 151648, source: "CLIENT-1", destination: "SERVER-1", label: 0, anomaly_score: 0.4, threshold: 0.7, threshold_semantics: "inclusive", configured_alert_budget_per_million: 1000, validation_event_count: 100000, target_validation_alert_count: 100, achieved_validation_alert_count: 100, achieved_validation_alerts_per_million: 1000, is_alert: false },
  { event_id: "e2", timestamp_seconds: 151708, source: "SERVER-1", destination: "DC-1", label: 1, anomaly_score: 0.9, threshold: 0.7, threshold_semantics: "inclusive", configured_alert_budget_per_million: 1000, validation_event_count: 100000, target_validation_alert_count: 100, achieved_validation_alert_count: 100, achieved_validation_alerts_per_million: 1000, is_alert: true },
  { event_id: "e3", timestamp_seconds: 151768, source: "DC-1", destination: "FILE-1", label: 1, anomaly_score: 0.85, threshold: 0.7, threshold_semantics: "inclusive", configured_alert_budget_per_million: 1000, validation_event_count: 100000, target_validation_alert_count: 100, achieved_validation_alert_count: 100, achieved_validation_alerts_per_million: 1000, is_alert: true },
];

const paths = [{ path_id: "path-ordered", event_ids: ["e2", "e3"], nodes: ["SERVER-1", "DC-1", "FILE-1"], score: 0.87, aggregation: "geometric_mean", edges: [
  { event_id: "e2", timestamp_seconds: 151708, source: "SERVER-1", destination: "DC-1", anomaly_score: 0.9, threshold: 0.7, threshold_semantics: "inclusive" },
  { event_id: "e3", timestamp_seconds: 151768, source: "DC-1", destination: "FILE-1", anomaly_score: 0.85, threshold: 0.7, threshold_semantics: "inclusive" },
] }];

async function mockApi(page: Page) {
  await page.route("http://127.0.0.1:8000/**", async (route) => {
    const url = new URL(route.request().url());
    let body: unknown;
    if (url.pathname === "/api/v1/runs") body = runs;
    else if (url.pathname === "/api/v1/results/comparison") body = comparison;
    else if (url.pathname.endsWith("/summary")) {
      const run = runs.find((candidate) => url.pathname.includes(candidate.run_id)) ?? runs[0];
      body = { ...run, threshold: 0.7, event_metrics: { f1: run.model_name === "tgn" ? 0.8 : 0.7, average_precision: 0.9, false_alerts_per_million: 10 }, path_metrics: { available: true }, timing: { total_seconds: 12 }, memory: { rss_delta_bytes: 268435456 } };
    } else if (url.pathname.endsWith("/events")) {
      expect(url.searchParams.get("alerts_only")).toBe("true");
      expect(Number(url.searchParams.get("limit"))).toBeLessThanOrEqual(2_000);
      body = events.filter((event) => event.is_alert);
    }
    else if (url.pathname.endsWith("/paths")) body = paths;
    else return route.abort();
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  });
}

test("compares runs and replays exact ordered evidence", async ({ page }) => {
  await mockApi(page);
  await page.goto("/research");
  await expect(page.getByRole("heading", { name: "Model comparison" })).toBeVisible();
  await expect(page.getByText("0.8000 ± 0.0400")).toBeVisible();
  await expect(page.getByText("42, 43, 44").first()).toBeVisible();
  await page.getByLabel("Research run").selectOption("graphsage-s42");
  await expect(page.getByLabel("Research run")).toHaveValue("graphsage-s42");
  await page.getByRole("button", { name: "Inspect tgn" }).click();
  await expect(page.getByLabel("Research run")).toHaveValue("tgn-s42");

  await page.getByRole("button", { name: "Replay", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Alert-path replay" })).toBeVisible();
  await expect(page.getByText(/bounded alert evidence/i)).toBeVisible();
  await expect(page.getByText(/LANL has no complete path truth/i).first()).toBeVisible();
  await expect(page.getByLabel("Event evidence").getByText("70.0%", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /event e2 at 42h 08m 28s/i }).click();
  await expect(page.getByText("Hop 1 of 2")).toBeVisible();
  await expect(page.getByLabel("Event evidence").getByText("90.0%", { exact: true })).toBeVisible();

  await page.getByLabel("Host filter").fill("NO-SUCH-HOST");
  await expect(page.getByText("No events in this half-open time window.")).toBeVisible();
});
