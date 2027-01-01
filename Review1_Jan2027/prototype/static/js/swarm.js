// What belongs to swarms and to stopping an attack: the record picture, who took part, the drill banner, the stop panel.
import { $, h, s, fill, icon, plural, num, toast, showTip, hideTip, clamp, mid } from "./util.js";
import { get, post } from "./api.js";
import { store, when, times, go } from "./store.js";
import { openMachine } from "./machines.js";

// ---------- overview: how close is the network to an alarm ----------
export function gauge(el) {
  const g = store.s?.swarm; if (!el) return;
  if (!g) return fill(el, h("p", { class: "empty" }, "Opening…"));
  if (!g.line || g.hours < g.needed) return fill(el, h("p", { class: "note" }, `Starts after ${g.needed} hours of logins. ${plural(g.hours, "hour")} so far.`));
  const row = (v, name, tip) => { const n = g.now[v], top = g.line[v], over = n > top, max = Math.max(top * 1.5, n, 4); return h("div", { class: `meter${over ? " over" : ""}`, "data-tip": tip }, h("span", {}, name), h("b", {}, num(n)), h("i", { style: { "--w": `${clamp(n / max, 0, 1) * 100}%`, "--at": `${(top / max) * 100}%` } }), h("small", {}, `alert above ${top}`)); };
  fill(el, row(0, "Unusual logins at once", "Unusual logins in the last 30 minutes whose machines and accounts are all different"), row(1, "Machines used by one account", "Machines from which one account made unusual logins in the last 30 minutes"));
}

// ---------- overview: the drill banner ----------
const play = async () => { try { await post("/api/control", { action: "play" }); } catch (e) { toast(e.message, true); } };
const toCase = (a, stop) => { store.stop = stop; go(`case/${encodeURIComponent(a.caught_case)}`); };
export function drill(el) {
  const t = store.s, a = t?.injected?.at(-1); if (!el) return; if (!a) return fill(el);
  const sw = a.strategy === "swarm", over = t.clock > a.ends_at, r = a.response, c = a.caught_case, unit = sw ? "logins" : "steps", name = sw ? "Swarm" : "Attack", held = c && !r && !t.playing && !over;
  const title = r ? `${name} stopped: ${a.made} of ${a.hops} ${unit} made` : c ? `${name} caught after ${a.caught_hops} of ${a.hops} ${unit}` : over ? (sw ? "The swarm was not noticed" : "The drill ended without a case") : a.made ? `${name} running: ${a.made} of ${a.hops} ${unit}` : `${name} starts in a moment`;
  const kind = { message_board: "Each agent has its own stolen account and its own machine.", shared_key: "All agents use one stolen account.", mimic: "Each agent copies a normal login." }[a.share];
  const text = r ? (a.refused + a.never || over ? `${plural(a.refused, "login")} refused, ${a.never} never tried because the intruder was already locked out.` : r.start > t.clock ? "Your measures start in a moment." : "Your measures are on.") : held ? "The replay is paused, so that you can decide." :
    c ? (over ? "Nobody stopped it, so it went on to the end." : "It is still going on.") : over ? (sw ? "Its logins were too ordinary or too slow to stand out. This is a known limit." : "These steps looked too ordinary for the current alert line. Check the strangest machines, or allow more alerts per day.") : sw ? kind : `Account used: ${a.credential}`;
  fill(el, h("section", { class: `panel drill${c ? " caught" : ""}${r ? " stopped" : ""}` }, h("div", {}, h("h2", {}, title), h("p", {}, text)),
    sw ? h("ol", { class: "agents", "aria-label": "One dot for each agent" }, a.agents.map((x, i) => h("li", { class: x, "data-tip": `Agent ${i + 1}: ${{ wait: "has not started", on: "is working", done: "made all its logins", stopped: "was stopped" }[x]}` }))) :
      h("ol", { class: "hops" }, a.path.map((x, i) => h("li", { class: i === 0 ? "src" : i <= a.made ? "done" : r && i <= a.made + a.refused ? "refused" : null }, h("i"), mid(x, 14)))),
    h("div", { class: "go" }, held && h("button", { class: "danger", id: "drill-stop", onclick: () => toCase(a, true) }, icon("hand"), sw ? "Stop the swarm" : "Stop the attack"), held && h("button", { onclick: play }, "Let it go on"), c && !held && h("button", { class: "primary", id: "drill-open", onclick: () => toCase(a) }, "Open the case"))));
}

// ---------- case page: the record of the last week ----------
export function record(el, w) {
  const n = w.bars.length, W = 1000, H = 250, T = 40, B = 34, R = 96, top = Math.max(w.value, ...w.bars, 1) * 1.12, x = (i) => (i * (W - R)) / n, y = (v) => H - B - (v / top) * (H - T - B), line = y(w.line), bw = (W - R) / n;
  const tip = (i) => (e) => showTip(e.clientX, e.clientY, h("strong", {}, when(w.start + i * 3600)), h("br"), `Most at once in this hour: ${w.bars[i]}`, h("br"), w.same[i] ? "About the same traffic as now, so it counts." : "Different traffic, so it does not count.");
  const days = []; for (let i = 0; i < n; i++) if ((w.start + i * 3600 + (store.s?.network?.epoch0 || 0)) % 86400 === 0) days.push(i);
  const label = (i) => when(w.start + i * 3600).replace(/ 00:00:00$/, "");
  fill(el, s("svg", { viewBox: `0 0 ${W} ${H}`, class: "week", role: "img", "aria-label": `Highest number of unusual logins at once in every hour of the last week. Now ${w.value}, earlier record of similar hours ${w.line}.` },
    days.map((i) => s("g", {}, s("line", { x1: x(i), x2: x(i), y1: T, y2: H - B, class: "day" }), s("text", { x: x(i) + 5, y: H - 11, class: "k" }, label(i)))),
    w.bars.map((v, i) => s("g", { onpointermove: tip(i), onpointerleave: hideTip }, s("rect", { x: x(i), y: T, width: bw, height: H - T - B, class: "hit" }), s("rect", { x: x(i) + 0.6, y: v ? y(v) : H - B - 1.5, width: bw - 1.2, height: v ? H - B - y(v) : 1.5, class: w.same[i] ? "same" : "other" }))),
    s("line", { x1: 0, x2: W - 6, y1: line, y2: line, class: "thr" }), s("text", { x: 4, y: line - 8, class: "thr-t" }, `Record of similar hours: ${w.line}`),
    s("rect", { x: W - R + 24, y: y(w.value), width: 44, height: H - B - y(w.value), rx: 3, class: "now" }), s("text", { x: W - R + 46, y: y(w.value) - 9, class: "now-t" }, w.value), s("text", { x: W - R + 46, y: H - 11, class: "k mid" }, "now")),
  h("ul", { class: "legend" }, h("li", {}, h("i", { class: "hot" }), "Now"), h("li", {}, h("i", { class: "same" }), `The ${w.hours} hours with about the same traffic`), h("li", {}, h("i", { class: "other" }), "Other hours")));
}

// ---------- case page: who took part ----------
export function pairs(el, c) {
  const l = c.path.slice(0, 60);
  fill(el, h("ol", { class: "pairs" }, l.map((p) => h("li", { class: p.refused ? "refused" : p.counted ? "counted" : null }, h("button", { class: "link", onclick: () => openMachine(p.src) }, mid(p.src, 12)), h("span", { class: "to", "data-tip": p.reason }), h("button", { class: "link", onclick: () => openMachine(p.dst) }, mid(p.dst, 12)),
    h("small", {}, mid(p.cred, 20), store.truth && p.truth && h("span", { class: "tag key" }, icon("flag"), p.agent >= 0 ? `Agent ${p.agent + 1}` : "Attacker"))))),
  h("p", { class: "axis-note" }, `Dark red: counted by the alarm. Light red: unusual logins that came with them.${l.some((p) => p.refused) ? " Crossed out: refused." : ""}`));
}

// ---------- case page: stop it ----------
const WAIT = [[0, "At once"], [60, "After 1 minute"], [300, "After 5 minutes"], [900, "After 15 minutes"]];
let pick = { lock: true, check: true, isolate: false, delay: 0 };
export function stopPanel(el, c, done) {
  if (!el) return;
  const a = (c.attack && store.s?.injected?.find((x) => x.id === c.attack.id)) || c.attack, m = c.measures, sw = a ? a.strategy === "swarm" : c.swarm && c.watch.kind === 0, what = sw ? "swarm" : "attack", over = a && store.s.clock > a.ends_at, sum = (l) => l.reduce((n, x) => n + x.logins, 0), none = (n) => (n ? plural(n, "ordinary login") : "no ordinary login");
  if (a?.response) return outcome(el, a, sw, m);
  const act = a && !over, last = "in the last hour";
  const rows = [["lock", `Lock ${plural(m.accounts.length, "account")}`, `Made ${none(sum(m.accounts))} ${last}.`, m.accounts.length], ["check", "Second factor for unusual logins", `For two hours. ${m.asked ? `${plural(m.asked, "ordinary login")} ${last} would have been asked.` : `No ordinary login ${last} would have been asked.`}`, 1], ["isolate", `Disconnect ${plural(m.machines.length, "machine")}`, `Made ${none(sum(m.machines))} ${last}.`, m.machines.length]].filter((x) => x[3]);
  const send = async (e) => { e.currentTarget.disabled = true; try { done(await post(`/api/case/${encodeURIComponent(c.id)}/respond`, pick)); toast("Measures are on. The replay goes on."); } catch (x) { toast(x.message, true); stopPanel(el, c, done); } };
  fill(el, h("h2", {}, `Stop this ${what}`), h("p", { class: "note" }, act ? "Choose what to switch off. TRAIL then plays out what would have happened." : a ? `The drill is over. ${a.made} of ${a.hops} ${sw ? "logins" : "steps"} were made before anybody acted.` : "TRAIL does not change your network. Use these lists, or the script below."),
    h("div", { class: "measures" }, rows.map(([k, t, n]) => h(act ? "label" : "div", {}, act && h("input", { type: "checkbox", id: `m-${k}`, checked: pick[k], onchange: (e) => { pick[k] = e.target.checked; } }), h("span", {}, h("b", {}, t), h("small", {}, n))))),
    act && h("div", { class: "act" }, h("label", {}, h("span", {}, "When do you act?"), h("select", { id: "delay", onchange: (e) => { pick.delay = +e.target.value; } }, WAIT.map(([v, t]) => h("option", { value: v, selected: v === pick.delay }, t)))), h("button", { class: "danger", id: "stop", onclick: send }, icon("hand"), `Stop the ${what}`)), lists(m));
}
function lists(m) {
  const names = (l) => h("ul", { class: "names" }, l.map((x) => h("li", {}, h("span", { class: "id" }, x.name), h("small", {}, x.logins ? plural(x.logins, "ordinary login") : "none"))));
  const copy = async () => { try { await navigator.clipboard.writeText(m.script); toast("Script copied"); } catch { toast("Select the text and copy it", true); } };
  return [h("details", {}, h("summary", {}, `${plural(m.accounts.length, "account")}, ${plural(m.machines.length, "machine")}`), m.accounts.length > 0 && [h("h3", {}, "Accounts"), names(m.accounts)], h("h3", {}, "Machines"), names(m.machines), m.skipped > 0 && h("p", { class: "note" }, `${plural(m.skipped, "machine account")} left out. Locking one would cut off the whole machine.`)),
    m.accounts.length > 0 && h("details", {}, h("summary", {}, "Script for a Windows domain"), h("p", { class: "note" }, "Read it, then run it yourself. It changes nothing until you remove -WhatIf."), h("pre", {}, m.script), h("button", { onclick: copy }, icon("copy"), "Copy"))];
}
function outcome(el, a, sw, m) {
  const r = a.response, p = a.price, saved = a.hops - a.made, over = store.s.clock > a.ends_at, left = saved - a.refused - a.never, unit = sw ? "logins" : "steps", part = (n, c, t) => n > 0 && h("i", { class: c, style: { flex: n }, "data-tip": `${n} ${t}` });
  const did = [r.lock && "accounts locked", r.check && "second factor on", r.isolate && "machines disconnected"].filter(Boolean).join(", ");
  fill(el, h("h2", {}, sw ? "The swarm is being stopped" : "The attack is being stopped"), h("p", { class: "note" }, `${did[0].toUpperCase()}${did.slice(1)}, ${r.delay ? `${Math.round(r.delay / 60)} min after the alarm` : "right after the alarm"}.`),
    h("p", { class: "big" }, h("b", {}, over ? saved : a.refused + a.never), ` of ${a.hops} ${unit} prevented`), h("div", { class: "split-bar" }, part(a.made, "made", "made"), part(a.refused, "refused", "refused"), part(a.never, "never", "never tried"), part(left, "left", "still to come")),
    h("ul", { class: "legend" }, h("li", {}, h("i", { class: "hot" }), `${a.made} made`), h("li", {}, h("i", { class: "refused" }), `${a.refused} refused`), h("li", {}, h("i", { class: "never" }), `${a.never} never tried`)),
    h("h3", {}, "Price for everybody else"), h("ul", { class: "plain" }, r.check && h("li", {}, p.asked ? `${plural(p.asked, "ordinary login")} had to show a second factor.` : "No ordinary login had to show a second factor."), r.lock && h("li", {}, p.locked ? `${plural(p.locked, "ordinary login")} by the owners of the locked accounts failed.` : "No ordinary login by a locked account."), r.isolate && h("li", {}, `${plural(p.isolated, "ordinary login")} from the disconnected machines failed.`), h("li", {}, `Counted over ${plural(p.minutes, "minute")} so far.`)), lists(m));
}
