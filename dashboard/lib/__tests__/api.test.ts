import { afterEach, describe, expect, it, vi } from "vitest";

import { getAlertEvents } from "@/lib/api";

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
