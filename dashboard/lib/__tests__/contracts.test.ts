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
          },
          {
            event_id: "2",
            timestamp_seconds: 30,
            source: "B",
            destination: "C",
            anomaly_score: 0.9,
            threshold: 0.7,
          },
        ],
      }).path_id,
    ).toBe("path-1");
  });

  it("rejects corrupt scores, timestamps, paths, and identifiers", () => {
    expect(() => eventRecordSchema.parse({
      event_id: "1", timestamp_seconds: -1, source: "A", destination: "B",
      label: 0, anomaly_score: 1.1, threshold: 0.5, is_alert: true,
    })).toThrow();
    expect(() => runInfoSchema.parse({ run_id: "", model_name: "" })).toThrow();
    expect(() => pathRecordSchema.parse({
      path_id: "bad", event_ids: ["1", "2"], nodes: ["A", "B", "D"], score: 0.5,
      aggregation: "geometric_mean", edges: [
        { event_id: "1", timestamp_seconds: 1, source: "A", destination: "B", anomaly_score: 0.5, threshold: 0.4 },
        { event_id: "2", timestamp_seconds: 2, source: "C", destination: "D", anomaly_score: 0.5, threshold: 0.4 },
      ],
    })).toThrow(/connected/);
    expect(() => comparisonRowSchema.parse({ model_name: "tgn" })).toThrow();
  });
});
