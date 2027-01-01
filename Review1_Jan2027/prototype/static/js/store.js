// One copy of the server state. Pages subscribe and redraw only what changed.
import { clock, ok } from "./util.js";

export const store = { s: null, cases: new Map(), truth: false };
const subs = new Set();
export const on = (fn) => { subs.add(fn); return () => subs.delete(fn); };
export const emit = (kind, data) => subs.forEach((fn) => fn(kind, data));

export const STATUS = { open: "New", progress: "In progress", confirmed: "Confirmed attack", dismissed: "False alarm" };
const DATE = { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false };
/** Log time as text: a real date when the log has one, otherwise "Day 8 09:12:03". */
export function when(t, net = store.s?.network) {
  if (!ok(t)) return "–";
  return net?.epoch0 != null ? new Date((net.epoch0 + t) * 1000).toLocaleString("en-GB", DATE).replace(",", "") : clock(t);
}
export const times = (x) => (!ok(x) ? "–" : x >= 1000 ? "1,000×+" : x >= 10 ? `${Math.round(x)}×` : `${x.toFixed(1)}×`);
export const waiting = () => (store.s?.cases || []).filter((c) => c.verdict === "open" || c.verdict === "progress");
export const go = (path) => { location.hash = `#/${path}`; };
