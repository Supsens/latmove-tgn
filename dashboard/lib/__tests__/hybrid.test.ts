import { describe, expect, it } from "vitest";
import { matchingExpertControl, pathReviewEvents, type HybridRun } from "@/lib/hybrid";
import type { PathRecord } from "@/lib/contracts";

describe("hybrid evidence controls", () => {
  const mean = { model_name: "tgn_gru_mean", dataset_hash: "dataset", seed: 42, expert_identities: { graph: "g", sequence: "s" } } satisfies Pick<HybridRun, "model_name" | "dataset_hash" | "seed" | "expert_identities">;
  it("does not verify a mean run against itself", () => {
    expect(matchingExpertControl([mean], "dataset", 42)).toBe(false);
    expect(matchingExpertControl([mean, { ...mean, model_name: "star_tgn_hybrid", expert_identities: { graph: "other", sequence: "s" } }], "dataset", 42)).toBe(false);
    expect(matchingExpertControl([mean, { ...mean, model_name: "star_tgn_hybrid" }], "dataset", 42)).toBe(true);
  });
  it("renders all saved path edges even outside the stream page", () => {
    const path = { path_id: "late", edges: [{ event_id: "9000", source: "A", destination: "B" }, { event_id: "9001", source: "B", destination: "C" }] } as PathRecord;
    const events = pathReviewEvents(path);
    expect(events.map((event) => event.event_id)).toEqual(["9000", "9001"]);
    expect(events.every((event) => event.is_alert)).toBe(true);
  });
});
