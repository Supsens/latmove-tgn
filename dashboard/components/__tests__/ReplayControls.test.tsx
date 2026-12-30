import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ReplayControls } from "@/components/ReplayControls";

describe("ReplayControls", () => {
  it("exposes replay state and updates speed and playback", () => {
    const onPlayingChange = vi.fn();
    const onSpeedChange = vi.fn();
    render(
      <ReplayControls
        playing={false}
        speed={1}
        onPlayingChange={onPlayingChange}
        onReset={vi.fn()}
        onSpeedChange={onSpeedChange}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Play replay" }));
    expect(onPlayingChange).toHaveBeenCalledWith(true);
    fireEvent.change(screen.getByLabelText("Replay speed"), { target: { value: "2" } });
    expect(onSpeedChange).toHaveBeenCalledWith(2);
  });
});
