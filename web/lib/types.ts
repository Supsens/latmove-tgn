export type EventRow = {
  t: number;
  src: string;
  dst: string;
  risk: number;
  injected: boolean;
  index: number;
};

export type Hop = {
  t: number;
  src: string;
  dst: string;
  risk: number;
  index: number;
};

export type AlertState = {
  threshold: number;
  path: string[];
  hops: Hop[];
  delay: number | null;
  explanation: string;
} | null;

export type GraphState = {
  path: string[];
  hops: Hop[];
  recent: EventRow[];
};

export type Meta = {
  threshold: number;
  n_nodes: number;
  n_events: number;
  cursor: number;
  has_checkpoint: boolean;
  slice: Record<string, unknown>;
};
