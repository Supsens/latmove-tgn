import { Pause, Play, RotateCcw } from "lucide-react";

interface ReplayControlsProps {
  playing: boolean;
  speed: number;
  onPlayingChange: (playing: boolean) => void;
  onReset: () => void;
  onSpeedChange: (speed: number) => void;
}

export function ReplayControls({ playing, speed, onPlayingChange, onReset, onSpeedChange }: ReplayControlsProps) {
  return (
    <div className="replay-controls">
      <button
        aria-label={playing ? "Pause replay" : "Play replay"}
        className="icon-button primary"
        onClick={() => onPlayingChange(!playing)}
        type="button"
      >
        {playing ? <Pause size={17} /> : <Play size={17} />}
      </button>
      <button aria-label="Reset replay" className="icon-button" onClick={onReset} type="button">
        <RotateCcw size={17} />
      </button>
      <label>
        <span>Speed</span>
        <select aria-label="Replay speed" value={speed} onChange={(event) => onSpeedChange(Number(event.target.value))}>
          <option value={0.5}>0.5×</option>
          <option value={1}>1×</option>
          <option value={2}>2×</option>
          <option value={4}>4×</option>
        </select>
      </label>
    </div>
  );
}
