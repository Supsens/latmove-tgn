import { afterEach, describe, expect, it, vi } from "vitest";

import { getAlertEvents, getScenarioRiskTrail, getScenarioSummary } from "@/lib/api";

describe("getAlertEvents", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("requests bounded alert evidence for replay", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [],
    });
    vi.stubGlobal("fetch", fetchMock);

    await getAlertEvents("run one");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/runs/run%20one/events?alerts_only=true&limit=2000",
      { cache: "no-store" },
    );
  });
});

describe("scenario endpoints", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("requests the risk trail for one scenario run", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ supported: false, events: [], hosts: {} }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await getScenarioRiskTrail("star run");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/scenario/runs/star%20run/risk-trail",
      { cache: "no-store" },
    );
  });

  it("requests a named scenario summary table", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => [],
    });
    vi.stubGlobal("fetch", fetchMock);

    await getScenarioSummary("metrics.csv");

    expect(fetchMock).toHaveBeenCalledWith(
      "http://127.0.0.1:8000/api/v1/scenario/summary?name=metrics.csv",
      { cache: "no-store" },
    );
  });
});
