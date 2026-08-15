import { describe, expect, it } from "vitest";

import { eventWindowQuery, formatDuration, formatRatio, formatScore, liveEventMetrics } from "@/lib/time";

describe("research display formatting", () => {
  it("uses a percentage scale for scores", () => {
    expect(formatScore(0.9)).toBe("90.0%");
  });

  it("keeps LANL seconds as relative duration instead of a Unix date", () => {
    expect(formatDuration(151648)).toBe("42h 07m 28s");
  });

  it("emits integer half-open event windows", () => {
    const query = eventWindowQuery(20.9, 30.8);
    expect(query.toString()).toBe("from_seconds=20&to_seconds=30");
  });
});

describe("research ratio formatting", () => {
  it("keeps small ranking metrics readable instead of rounding to 0.0%", () => {
    expect(formatRatio(0)).toBe("0");
    expect(formatRatio(0.0224)).toBe("0.0224");
    expect(liveEventMetrics([
      { label: 1, is_alert: true },
      { label: 0, is_alert: true },
      { label: 1, is_alert: false },
    ])).toMatchObject({ tp: 1, fp: 1, fn: 1, tn: 0, alerts: 2, seen: 3 });
  });
});
