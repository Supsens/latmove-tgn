import { describe, expect, it } from "vitest";

import {
  comparisonRowSchema,
  eventRecordSchema,
  pathRecordSchema,
  runInfoSchema,
} from "@/lib/contracts";

describe("artifact contracts", () => {
  it("accepts connected, chronological path hops", () => {
    expect(
      pathRecordSchema.parse({
        path_id: "path-1",
        event_ids: ["1", "2"],
        nodes: ["A", "B", "C"],
        score: 0.9,
        aggregation: "geometric_mean",
        edges: [
          {
            event_id: "1",
            timestamp_seconds: 20,
            source: "A",
            destination: "B",
            anomaly_score: 0.8,
            threshold: 0.7,
            threshold_semantics: "inclusive",
          },
          {
            event_id: "2",
            timestamp_seconds: 30,
            source: "B",
            destination: "C",
            anomaly_score: 0.9,
            threshold: 0.7,
            threshold_semantics: "inclusive",
          },
        ],
      }).path_id,
    ).toBe("path-1");
  });

  it("honours strict and inclusive threshold semantics", () => {
    const decision = {
      event_id: "1", timestamp_seconds: 1, source: "A", destination: "B",
      label: 0, anomaly_score: 0.9, threshold: 0.9,
      configured_alert_budget_per_million: 100,
      validation_event_count: 100_000,
      target_validation_alert_count: 10,
      achieved_validation_alert_count: 9,
      achieved_validation_alerts_per_million: 90,
    };
    expect(eventRecordSchema.parse({
      ...decision, threshold_semantics: "strict", is_alert: false,
    }).is_alert).toBe(false);
    expect(() => eventRecordSchema.parse({
      ...decision, threshold_semantics: "inclusive", is_alert: false,
    })).toThrow(/threshold/);
  });

  it("rejects corrupt scores, timestamps, paths, and identifiers", () => {
    expect(() => eventRecordSchema.parse({
      event_id: "1", timestamp_seconds: -1, source: "A", destination: "B",
      label: 0, anomaly_score: 1.1, threshold: 0.5,
      configured_alert_budget_per_million: 100,
      validation_event_count: 100_000,
      target_validation_alert_count: 10,
      achieved_validation_alert_count: 10,
      achieved_validation_alerts_per_million: 100,
      threshold_semantics: "inclusive", is_alert: true,
    })).toThrow();
    expect(() => runInfoSchema.parse({ run_id: "", model_name: "" })).toThrow();
    expect(() => pathRecordSchema.parse({
      path_id: "bad", event_ids: ["1", "2"], nodes: ["A", "B", "D"], score: 0.5,
      aggregation: "geometric_mean", edges: [
        { event_id: "1", timestamp_seconds: 1, source: "A", destination: "B", anomaly_score: 0.5, threshold: 0.4, threshold_semantics: "inclusive" },
        { event_id: "2", timestamp_seconds: 2, source: "C", destination: "D", anomaly_score: 0.5, threshold: 0.4, threshold_semantics: "inclusive" },
      ],
    })).toThrow(/connected/);
    expect(() => comparisonRowSchema.parse({ model_name: "tgn" })).toThrow();
  });
});
