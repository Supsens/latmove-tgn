import { describe, expect, it, vi } from "vitest";

import { streamDecisions } from "@/lib/live";

describe("live SSE", () => {
  it("resumes with authorization and parses a decision split across network chunks", async () => {
    const decision = {
      schema_version: "auth-decision-v1", event_id: 2, environment_id: "lab",
      processing_sequence: 2, state_epoch: "epoch", model_name: "tgn", bundle_hash: "hash",
      event_time_us: 1, received_time_us: 2, source_host: "a", destination_host: "b",
      anomaly_score: .5, threshold: .6, threshold_semantics: "strict", is_alert: false,
      calibration_status: "uncalibrated", calibrated_probability: null, warm_up: true,
      missing_fields: [], unknown_categories: [], evidence_event_ids: [2],
      scoring_latency_ms: 1, receive_to_decision_ms: 2, original_event_ref: "record:2",
      original_record: "<script>untrusted log</script>",
    };
    const payload = `: heartbeat\n\nid: 2\nevent: decision\ndata: ${JSON.stringify(decision)}\n\n`;
    const encoder = new TextEncoder();
    const fetcher = vi.fn().mockResolvedValue(new Response(new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(payload.slice(0, 76)));
        controller.enqueue(encoder.encode(payload.slice(76)));
        controller.close();
      },
    })));
    vi.stubGlobal("fetch", fetcher);
    try {
      const consume = vi.fn();
      await streamDecisions("http://localhost", "reader", 1, new AbortController().signal, consume);
      expect(fetcher.mock.calls[0][1].headers).toEqual({
        Authorization: "Bearer reader", "Last-Event-ID": "1",
      });
      expect(consume).toHaveBeenCalledExactlyOnceWith(decision);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
