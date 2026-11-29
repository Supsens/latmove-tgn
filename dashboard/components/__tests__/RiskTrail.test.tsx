import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { RiskTrail } from "@/components/RiskTrail";
import type { RiskTrail as RiskTrailData } from "@/lib/contracts";

const supported: RiskTrailData = {
  supported: true,
  events: [
    { event_id: "a", timestamp: 1, source: "A", destination: "B", score: 0.9, source_risk: 0, destination_risk: 0, novelty: 1 },
    { event_id: "b", timestamp: 2, source: "B", destination: "C", score: 0.8, source_risk: 0, destination_risk: 0.5, novelty: 1 },
  ],
  hosts: { C: { risk: 0.5, updated_at: 2 } },
};

describe("RiskTrail", () => {
  it("charts past-only taint and names first-contact edges", () => {
    const { container } = render(<RiskTrail trail={supported} />);
    expect(screen.getByRole("img", { name: /taint over time/i })).toBeDefined();
    const titles = [...container.querySelectorAll("circle title")].map(
      (node) => node.textContent,
    );
    expect(titles).toContain("First contact A → B");
    expect(screen.getByText(/Most tainted hosts/i)).toBeDefined();
    expect(screen.getByText(/last touched t=2/)).toBeDefined();
  });

  it("explains absence instead of inventing a trail", () => {
    render(<RiskTrail trail={{ supported: false, events: [], hosts: {} }} />);
    expect(screen.getByText(/does not expose a past-only risk signal/i)).toBeDefined();
  });
});
