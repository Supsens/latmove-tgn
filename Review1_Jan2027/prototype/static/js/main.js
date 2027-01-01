// Shell: navigation, the bar on top, routing and the event stream.
import { $, h, fill, icon, toast, wireTips, plural } from "./util.js";
import { get, post, stream, onLink } from "./api.js";
import { store, emit, go, waiting } from "./store.js";
import * as overview from "./overview.js";
import * as cases from "./cases.js";
import * as machines from "./machines.js";
import * as data from "./data.js";
import * as settings from "./settings.js";
import * as results from "./results.js";
import * as how from "./how.js";
import { openAttack } from "./attack.js";

const PAGES = { overview, cases, case: { open: cases.openCase }, machines, data, settings, results, how };
const NAV = [["overview", "Overview", "map"], ["cases", "Cases", "cases"], ["machines", "Machines", "machine"], ["data", "Data sources", "data"], null, ["results", "Model results", "chart"], ["how", "How it works", "route"], ["settings", "Settings", "gear"]];
let leave = null, now = "";

function side() {
  const n = waiting().length;
  fill($("side"), h("a", { class: "logo", href: "#/overview" }, h("span", { class: "mark", "aria-hidden": "true" }), h("span", {}, "TRAIL")),
    NAV.map((x) => x ? h("a", { href: `#/${x[0]}`, "data-nav": x[0], "aria-current": now === x[0] || (now === "case" && x[0] === "cases") ? "page" : null }, icon(x[2]), h("span", {}, x[1]), x[0] === "cases" && n > 0 && h("b", { class: "count", "aria-label": `${n} waiting` }, n)) : h("hr")));
}

let nets = [];
async function bar() {
  const s = store.s, n = s?.network;
  const pick = h("select", { id: "network", "aria-label": "Network on screen", onchange: async (e) => { const v = e.target.value; if (v === "+") { e.target.value = n?.id || ""; go("data"); return; } await open(v); } },
    !n && h("option", { value: "" }, "Choose a network"),
    [["Your networks", nets.filter((x) => x.own)], ["Recorded demo days", nets.filter((x) => !x.own)]].map(([t, l]) => l.length > 0 && h("optgroup", { label: t }, l.map((x) => h("option", { value: x.id }, x.name)))),
    h("option", { value: "+" }, "Import a log…"));
  pick.value = n?.id || "";
  const live = s?.live, mine = live?.network && live.network === n?.id, ago = live?.last ? Date.now() / 1000 - live.last : null;
  fill($("bar"), h("label", { class: "net" }, h("span", {}, "Network"), pick),
    live?.network && h("button", { class: `live${ago != null && ago < 300 ? " on" : ""}`, onclick: () => mine ? go("data") : open(live.network), "data-tip": ago == null ? "Waiting for the first login from the collector" : `Last login received ${ago < 90 ? `${Math.round(ago)} seconds` : `${Math.round(ago / 60)} minutes`} ago` }, h("i"), ago != null && ago < 300 ? "Watching live" : "Live: waiting for logins"),
    h("span", { class: "grow" }),
    n?.can_inject && h("button", { id: "attack-open", class: "danger", onclick: openAttack }, icon("bolt"), "Simulate an attack"),
    h("button", { id: "theme", class: "ghost square", "aria-label": "Change between light and dark", "data-tip": "Light or dark", onclick: theme }, icon("theme")));
}
function theme() {
  const d = document.documentElement.dataset, v = d.theme === "dark" ? "light" : "dark";
  d.theme = v; localStorage.setItem("trail-theme", v); emit("theme");
}
export async function open(id) {
  store.opening = true; go("overview"); emit("state"); $("network").disabled = true;
  try { await post("/api/load", { network: id }); } catch (e) { toast(e.message, true); } finally { store.opening = false; bar(); emit("state"); }
}
export async function refreshNets() { try { nets = await get("/api/networks"); } catch { /* shown by the connection banner */ } bar(); return nets; }

function route() {
  const [page, ...rest] = location.hash.replace(/^#\/?/, "").split("/"), name = PAGES[page] ? page : "overview";
  leave?.(); leave = null; now = name; side(); closeDrawer();
  $("page").className = `p-${name}`; fill($("page")); $("page").scrollTop = 0;
  const r = PAGES[name].open(decodeURIComponent(rest.join("/")));
  if (typeof r === "function") leave = r;
  document.title = `${(NAV.find((x) => x?.[0] === name) || ["", "Case"])[1]} · TRAIL`;
}
export function closeDrawer() { const d = $("drawer"); d.hidden = true; fill(d); }

let first = true;
stream({
  state(s) {
    const changed = store.s?.network?.id !== s.network?.id; store.s = s;
    if (changed) { store.cases.clear(); refreshNets(); } else bar();
    side(); emit(changed ? "network" : "state", s);
    if (first) { first = false; if (!s.network) start(); }
  },
  tick(t) { const s = store.s; if (!s) return; Object.assign(s, { clock: t.clock, t1: t.t1, processed: t.processed, total: t.total, events_per_second: t.events_per_second, counts: t.counts, review: t.review, swarm: t.swarm, injected: t.injected }); emit("tick", t); },
  case(c) { store.cases.set(c.id, c); emit("case", c); },
  job(j) { if (store.s) store.s.job = j; emit("job", j); },
  alert(c) { toast(`New case: ${c.title}`, true); },
  problem(p) { toast(p.text, true); },
});
/** First visit: show the newest own network, or the quiet demo day. */
async function start() { const l = await refreshNets(), x = l.find((n) => n.own) || l.find((n) => n.id === "lanl-quiet") || l[0]; if (x) { try { await post("/api/load", { network: x.id }); } catch (e) { toast(e.message, true); } } }

onLink((up) => { $("lost").hidden = up; });
wireTips();
addEventListener("hashchange", route);
addEventListener("keydown", (e) => { if (e.key === "Escape" && !$("drawer").hidden) closeDrawer(); });
setInterval(() => { if (store.s?.live?.network) bar(); }, 15000);
refreshNets(); route();
