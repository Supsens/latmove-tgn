import { describe, expect, it } from "vitest";

import { eventWindowQuery, formatDuration, formatScore } from "@/lib/time";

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
