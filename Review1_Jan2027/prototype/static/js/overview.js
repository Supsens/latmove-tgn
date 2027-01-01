// Overview: what needs attention now, the live map, and the day as a strip.
import { $, h, s, fill, icon, num, short, plural, span, mid, showTip, hideTip, toast, clamp } from "./util.js";
import { get, post } from "./api.js";
import { store, on, when, times, waiting, go } from "./store.js";
import { HostGraph } from "./graph.js";
import { openMachine } from "./machines.js";

const SPEEDS = [[60, "1 min per second"], [600, "10 min per second"], [1200, "20 min per second"], [3600, "1 hour per second"]];
let graph, strip = null, stripAt = 0, known = new Set();

export function open() {
  known = new Set((store.s?.cases || []).map((c) => c.id));
  fill($("page"),
    h("header", { class: "top" }, h("div", { id: "headline", "aria-live": "polite" }), h("div", { id: "play", class: "play" })),
    h("div", { id: "drill" }),
    h("div", { class: "cols" },
      h("section", { class: "panel map", "aria-label": "Live map" },
        h("div", { class: "map-head" }, h("h2", {}, "Live map"), h("ul", { class: "legend" }, [["quiet", "Normal"], ["warm", "Unusual"], ["hot", "In a case"]].map(([c, t]) => h("li", {}, h("i", { class: c }), t))), h("label", { id: "truth-wrap", class: "check" }, h("input", { type: "checkbox", id: "truth", checked: store.truth, onchange: (e) => { store.truth = e.target.checked; graph.setTruth(store.truth); review(); } }), h("span", {}, "Show answer key"))),
        h("div", { class: "canvas" }, h("canvas", { id: "map", role: "img", "aria-label": "Machines are dots. Arrows are logins. Red marks an open case." }), h("div", { id: "blank" })),
        h("div", { id: "strip" })),
      h("div", { class: "rail" },
        h("section", { class: "panel" }, h("div", { class: "row" }, h("h2", {}, "Needs review"), h("a", { href: "#/cases" }, "All cases")), h("div", { id: "queue" })),
        h("section", { class: "panel" }, h("div", { class: "row" }, h("h2", {}, "Strangest machines"), h("a", { href: "#/machines" }, "All machines")), h("div", { id: "review" })))));
  drawn = "";
  graph = new HostGraph($("map"), {
    hover(hot, x, y) { if (!hot?.id) return hideTip(); const c = graph.caseHosts.get(hot.id); showTip(x, y, h("strong", {}, hot.id), h("br"), c ? "Part of an open case. Click for details." : "Click for details."); },
    pick: openMachine,
  });
  graph.setTruth(store.truth); all();
  const off = on((kind, d) => {
    if (kind === "network") { graph.reset(); strip = null; known = new Set(); all(); }
    else if (kind === "state") all();
    else if (kind === "tick") { graph.ingest(d.events, d.hosts); head(); review(); timeline(); drill(); blank(); }
    else if (kind === "case") links();
    else if (kind === "theme") graph.theme();
  });
  return () => { off(); hideTip(); };
}

function all() { if (!$("headline")) return; const t = store.s; graph.setFew((t?.network?.report?.machines || 999) <= 40); rest(); graph.threshold = t?.threshold || 1000; graph.setPlaying(!!t?.playing); head(); controls(); queue(); review(); links(); drill(); blank(); timeline(true); $("truth-wrap").hidden = !(t?.network?.has_truth || t?.injected.length); }

function head() {
  const t = store.s, el = $("headline"); if (!el) return;
  if (!t?.network || store.opening) return fill(el, h("h1", {}, "Opening the network…"), h("p", {}, "This takes a few seconds."));
  const n = waiting().length, done = t.processed, end = t.clock >= t.t1;
  const title = !done ? "Ready to check this day" : n ? `${plural(n, "case")} ${n === 1 ? "needs" : "need"} review` : end ? "No open cases" : "No cases so far";
  fill(el, h("h1", { class: n ? "hot" : null }, title), h("p", {}, done ? [h("b", {}, num(done)), ` logins checked up to ${when(t.clock)}`, end ? (n ? "" : ". Still look at the strangest machines.") : `, ${num(Math.max(0, t.total - done))} to go`] : `${num(t.total)} logins are recorded. Press Play to watch TRAIL check them one by one.`));
}

function controls() {
  const t = store.s, el = $("play"); if (!el) return; if (!t?.network || store.opening) return fill(el);
  const act = (action, speed) => async () => { try { await post("/api/control", { action, speed }); if (action === "reset") graph.reset(); } catch (e) { toast(e.message, true); } };
  const end = t.clock >= t.t1, live = t.live?.network === t.network.id;
  if (t.rush) return fill(el, h("span", { class: "busy" }, h("i", { class: "spin" }), "Checking all logins"), h("button", { onclick: act("pause") }, "Stop"));
  if (live && end) return fill(el);
  const sel = h("select", { id: "speed", "aria-label": "Replay speed", onchange: (e) => act(t.playing ? "play" : "speed", +e.target.value)() }, SPEEDS.map(([v, n]) => h("option", { value: v }, n)), !SPEEDS.some(([v]) => v === t.speed) && h("option", { value: t.speed }, "Drill speed"));
  sel.value = t.speed;
  fill(el, end ? h("button", { id: "replay", onclick: act("reset") }, icon("reset"), "Start again") : [
    h("button", { id: "playpause", class: "primary", onclick: () => act(t.playing ? "pause" : "play", +sel.value)() }, icon(t.playing ? "pause" : "play"), t.playing ? "Pause" : "Play"), sel,
    h("button", { id: "finish", onclick: act("finish"), "data-tip": "Check every remaining login as fast as this computer can" }, icon("next"), "Skip to the end"),
    t.processed > 0 && h("button", { id: "replay", class: "ghost square", "aria-label": "Start again", "data-tip": "Start again", onclick: act("reset") }, icon("reset"))]);
}

export const card = (c) => h("a", { class: `case v-${c.verdict}${known.has(c.id) ? "" : " fresh"}`, href: `#/case/${encodeURIComponent(c.id)}` },
  h("span", { class: "lvl", "data-tip": `Suspicion is ${times(c.times)} the alert line` }, times(c.times)), h("span", { class: "what" }, h("b", {}, c.title), h("small", {}, `${plural(c.steps, "login")} over ${span(c.updated - c.first)}, ${when(c.opened)}`, c.drill && h("em", {}, "Drill"))));

function queue() {
  const el = $("queue"); if (!el) return; const l = waiting(), t = store.s;
  fill(el, l.length ? [l.slice(0, 5).map(card), l.length > 5 && h("a", { class: "more", href: "#/cases" }, `${l.length - 5} more`)] : h("p", { class: "empty" }, t?.processed ? "No open cases. A case opens when linked odd logins cross the alert line." : "Cases appear here as soon as one opens."));
  for (const c of l) known.add(c.id);
}
function review() {
  const el = $("review"); if (!el) return; const l = (store.s?.review || []).slice(0, 5), key = store.truth;
  fill(el, l.length ? h("ol", { class: "odd" }, l.map((r) => h("li", {}, h("button", { onclick: () => openMachine(r.host) }, h("b", {}, mid(r.host, 22), key && r.truth > 0 && h("span", { class: "tag key", "data-tip": "The answer key says attackers used this machine" }, icon("flag"), "Attacker")), h("small", {}, r.reason))))) : h("p", { class: "empty" }, "The machines with the most unusual logins appear here, even when no case opens."));
}
/** Nothing is moving: draw the latest logins, so the map is never empty. */
let drawn = "";
async function rest() {
  const t = store.s, k = `${t?.network?.id}|${t?.processed}`; if (!t?.processed || t.playing || graph.nodes.size > 12 || drawn === k) return; drawn = k;
  try { const d = await get("/api/recent"); if ($("map") && !store.s.playing) { graph.ingest(d.events, d.hosts); blank(); } } catch { /* the map stays as it is */ }
}
async function links() {
  const l = waiting().slice(0, 12), map = new Map(), pairs = [];
  for (const c of l) { let d = store.cases.get(c.id); if (!d || d.steps !== c.steps) { try { d = await get(`/api/case/${encodeURIComponent(c.id)}`); store.cases.set(c.id, d); } catch { continue; } } for (const p of d.path) { map.set(p.src, c.id); map.set(p.dst, c.id); pairs.push([p.src, p.dst]); } }
  if ($("map")) graph.setCases(map, pairs.slice(0, 80));
}
function blank() {
  const t = store.s, el = $("blank"); if (!el) return;
  fill(el, t?.network && !t.processed && !t.playing && h("p", {}, "Machines appear as dots. Arrows are logins. Press Play."), t?.network && t.processed > 0 && !t.playing && graph.nodes.size === 0 && h("p", {}, "No open cases to draw. Use Start again to watch the logins from the beginning."));
}

/** A launched attack: where it is now and whether it was caught. */
function drill() {
  const el = $("drill"), t = store.s, a = t?.injected?.at(-1); if (!el) return; if (!a) return fill(el);
  const frac = clamp((t.clock - a.starts_at) / Math.max(1, a.ends_at - a.starts_at), 0, 1), at = t.clock < a.starts_at ? 0 : Math.min(a.hops, Math.floor(frac * (a.hops - 1) + 1e-6) + 1), c = a.caught_case;
  fill(el, h("section", { class: `panel drill${c ? " caught" : ""}` }, h("div", {}, h("h2", {}, c ? `Caught after ${a.caught_hops} of ${a.hops} steps` : at >= a.hops && t.clock > a.ends_at ? "The drill ended without a case" : at ? `Attack running: step ${at} of ${a.hops}` : "Attack starts in a moment"),
    h("p", {}, c ? "The steps below are the real path of the attack. Open the case to compare." : at >= a.hops && t.clock > a.ends_at ? "These steps looked too ordinary for the current alert line. Check the strangest machines, or allow more alerts per day." : `Account used: ${a.credential}`)),
  h("ol", { class: "hops" }, a.path.map((x, i) => h("li", { class: i === 0 ? "src" : i <= at ? "done" : null }, h("i"), mid(x, 14)))),
  c && h("a", { class: "button primary", href: `#/case/${encodeURIComponent(c)}` }, "Open the case")));
}

async function timeline(force) {
  const t = store.s; if (!t?.network || !$("strip")) return;
  if (!force && performance.now() - stripAt < 900) return; stripAt = performance.now();
  let d; try { d = await get("/api/timeline"); } catch { return; } const el = $("strip"); if (!el) return;
  const W = 960, H = 64, n = d.logins.length, w = W / n, top = Math.max(...d.logins, 1), x = ((t.clock - d.t0) / Math.max(1, d.t1 - d.t0)) * W;
  const tip = (e) => { const b = el.querySelector("svg").getBoundingClientRect(), i = clamp(Math.floor(((e.clientX - b.left) / b.width) * n), 0, n - 1), a = d.t0 + (i * (d.t1 - d.t0)) / n; showTip(e.clientX, e.clientY, h("strong", {}, when(a)), h("br"), `${num(d.logins[i])} logins`, d.level[i] >= 1 && [h("br"), `Alert: ${times(d.level[i])} the alert line`]); };
  fill(el, s("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", role: "img", "aria-label": "Logins over time. Red marks show alerts.", onpointermove: tip, onpointerleave: hideTip },
    s("line", { x1: 0, x2: W, y1: H - 1, y2: H - 1, class: "axis" }),
    d.logins.map((v, i) => v > 0 && s("rect", { x: i * w + 1, width: w - 2, y: H - 1 - (v / top) * (H - 16), height: (v / top) * (H - 16), class: d.level[i] >= 1 ? "hot" : "bar" })),
    d.level.map((v, i) => v >= 1 && s("rect", { x: i * w + 1, width: w - 2, y: 2, height: 6, class: "hot" })),
    x < W - 2 && s("line", { x1: x, x2: x, y1: 0, y2: H, class: "now" })),
  h("div", { class: "ends" }, h("span", {}, when(d.t0)), h("span", {}, "Logins over time. Red marks are alerts."), h("span", {}, when(d.t1))));
}
