// The case list, and one case as a full page: the trail, how suspicion grew, and what to do next.
import { $, h, s, fill, icon, plural, span, toast, mid, clamp, showTip, hideTip } from "./util.js";
import { get, post } from "./api.js";
import { store, on, when, times, STATUS, go } from "./store.js";
import { HostGraph } from "./graph.js";
import { openMachine } from "./machines.js";
import { record, pairs as members, stopPanel } from "./swarm.js";

let filter = "waiting", find = "";
const FILTERS = [["waiting", "Needs review"], ["all", "All"], ["confirmed", "Confirmed"], ["dismissed", "False alarms"]];
const fits = (c) => (filter === "all" || (filter === "waiting" ? c.verdict === "open" || c.verdict === "progress" : c.verdict === filter)) && (!find || `${c.title} ${c.lead_host} ${c.lead_cred}`.toLowerCase().includes(find));

export function open() {
  const q = h("input", { type: "search", placeholder: "Search machine or account", "aria-label": "Search cases", value: find, oninput: () => { find = q.value.trim().toLowerCase(); list(); } });
  fill($("page"), h("header", { class: "page-head" }, h("h1", {}, "Cases"), h("p", {}, "A case is a chain of linked logins that crossed the alert line, or a swarm: more odd logins at once than in any similar hour.")),
    h("div", { class: "tools" }, h("div", { class: "seg", role: "group", "aria-label": "Filter" }, FILTERS.map(([k, t]) => h("button", { "data-f": k, "aria-pressed": String(filter === k), onclick: () => { filter = k; document.querySelectorAll("[data-f]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.f === k))); list(); } }, t))), h("label", { class: "find" }, icon("search"), q), h("span", { class: "grow" }), h("a", { class: "button", href: "/api/cases.csv", download: "cases.csv" }, icon("download"), "Export list")),
    h("section", { class: "panel flush", id: "list" }));
  list(); return on((k) => { if (k === "state" || k === "network") list(); });
}
const tag = (v) => h("span", { class: `tag s-${v}` }, STATUS[v]);
function list() {
  const el = $("list"); if (!el) return; const l = (store.s?.cases || []).filter(fits);
  fill(el, l.length ? h("table", { class: "cases" }, h("thead", {}, h("tr", {}, ["Suspicion", "What happened", "First login", "Logins", "Machines", "Status"].map((t, i) => h("th", { class: i === 3 || i === 4 ? "num" : null }, t)))),
    h("tbody", {}, l.map((c) => h("tr", { onclick: () => go(`case/${encodeURIComponent(c.id)}`) }, h("td", {}, h("span", { class: "lvl", "data-tip": `${times(c.times)} ${c.swarm ? "the record of similar hours" : "the alert line"}` }, times(c.times))), h("td", {}, h("a", { href: `#/case/${encodeURIComponent(c.id)}`, onclick: (e) => e.stopPropagation() }, c.title), c.drill && h("em", { class: "tag" }, "Drill")), h("td", {}, when(c.first)), h("td", { class: "num" }, c.steps), h("td", { class: "num" }, c.hosts), h("td", {}, tag(c.verdict)))))) :
    h("p", { class: "empty" }, (store.s?.cases || []).length ? "No case matches this filter." : "No cases yet. Check some logins first, or simulate an attack."));
}

// ---------- one case ----------
export function openCase(id) {
  let c = null, g = null;
  const page = $("page"); fill(page, h("p", { class: "empty" }, "Opening the case…"));
  const load = async (quiet) => {
    let d; try { d = await get(`/api/case/${encodeURIComponent(id)}`); } catch (e) { if (!quiet || !c) fill(page, h("p", { class: "empty" }, h("strong", {}, "This case is not available"), e.message, h("br"), h("a", { href: "#/cases" }, "Back to all cases"))); return; }
    if (!$("page").classList.contains("p-case")) return; const old = c; c = d; store.cases.set(id, d);
    if (old && old.linked !== d.linked) { c.note = $("note")?.value ?? c.note; draw(); }                  // a swarm grows: its logins no longer hang together
    else if (!old) draw(); else if (old.steps !== d.steps || old.verdict !== d.verdict || old.evidence !== d.evidence || old.log.length !== d.log.length) refresh(old.steps !== d.steps);
  };
  const draw = () => {
    fill(page, h("a", { class: "crumb", href: "#/cases" }, icon("back"), "All cases"),
      h("header", { class: "case-head" }, h("div", {}, h("h1", { id: "c-title" }), h("p", { id: "c-sub" })), h("div", { class: "acts" }, h("a", { class: "button", href: `/api/case/${encodeURIComponent(id)}/report`, target: "_blank", rel: "noopener" }, icon("page"), "Report"), h("a", { class: "button", href: `/api/case/${encodeURIComponent(id)}/csv`, download: `${id}.csv` }, icon("download"), "Logins"))),
      h("div", { class: "case-cols" }, h("div", {},
        c.swarm && h("section", { class: "panel" }, h("h2", {}, c.watch.kind ? "One account on more machines than in any similar hour" : "More at once than in any similar hour"), h("p", { class: "note" }, c.watch.kind ? "Each bar is one hour of the last week: the most machines from which one account made unusual logins at once." : "Each bar is one hour of the last week: the most unusual logins that came together. A swarm has no trail, but it breaks the record."), h("div", { id: "week" })),
        !c.linked && h("section", { class: "panel" }, h("h2", {}, "Who took part"), h("div", { id: "pairs" })),
        c.linked && h("section", { class: "panel" }, h("h2", {}, "The trail"), h("p", { class: "note" }, "Follow the numbers. Each arrow is a login from one machine to the next. Green means refused."), h("div", { class: "canvas trail" }, h("canvas", { id: "trail", role: "img", "aria-label": "The path of this case, step by step. The same steps are listed in the table below." }))),
        !c.swarm && h("section", { class: "panel" }, h("h2", {}, "How suspicion grew"), h("p", { class: "note" }, "Each bar is one login. Suspicion carries over from step to step, so a chain can cross the line even when single steps look harmless."), h("div", { id: "stairs" })),
        h("section", { class: "panel flush" }, h("h2", {}, c.swarm ? "Every login" : "Every step"), h("div", { id: "steps" }))),
      h("aside", {}, h("section", { class: "panel stop", id: "stop-panel" }), h("section", { class: "panel" }, h("h2", {}, "Your decision"), h("div", { id: "verdict", class: "verdict" }), h("label", { class: "stack" }, h("span", {}, "Notes"), h("textarea", { id: "note", rows: 4, placeholder: "What did you find? Who did you ask?" }, c.note)), h("button", { id: "save-note", class: "primary", onclick: () => save(c.verdict, "Notes saved") }, "Save notes"), h("div", { id: "log" })),
        h("section", { class: "panel" }, h("h2", {}, "Why this is suspicious"), h("ul", { id: "why", class: "plain" })), h("section", { class: "panel" }, h("h2", {}, "What to do next"), h("ol", { id: "todo", class: "plain" })), h("section", { class: "panel", id: "ignore" }))));
    g = null; if (c.linked) g = new HostGraph($("trail"), { hover(hot, x, y) { if (hot?.step != null) { const p = c.path[hot.step]; showTip(x, y, h("strong", {}, `Step ${hot.step + 1}`), h("br"), p.reason); mark(hot.step); } else { hot?.id ? showTip(x, y, h("strong", {}, hot.id), h("br"), "Click for details.") : hideTip(); mark(-1); } }, pick: openMachine });
    g?.setTruth(store.truth); refresh(true);
    if (store.stop) { store.stop = false; $("stop-panel").scrollIntoView({ block: "center" }); $("stop")?.focus(); }
  };
  const mark = (i) => document.querySelectorAll("#steps tbody tr").forEach((r, k) => r.classList.toggle("hot", k === i));
  const save = async (verdict, msg) => { try { c = await post(`/api/case/${encodeURIComponent(id)}`, { verdict, note: $("note").value }); store.cases.set(id, c); refresh(false); toast(msg); } catch (e) { toast(e.message, true); } };
  const stop = () => stopPanel($("stop-panel"), c, (d) => { c = d; store.cases.set(id, d); refresh(false); });
  const refresh = (moved) => {
    stop();
    fill($("c-title"), c.title, c.drill && h("span", { class: "tag" }, "Drill"));
    fill($("c-sub"), h("span", { class: "lvl big" }, times(c.times)), h("span", {}, `${c.swarm ? "the record of similar hours" : "the alert line"}. ${plural(c.steps, "login")} on ${plural(c.hosts, "machine")}, from ${when(c.timeline_from)} to ${when(c.timeline_to)}.`));
    fill($("verdict"), Object.entries(STATUS).map(([k, t]) => h("button", { class: `s-${k}`, "aria-pressed": String(c.verdict === k), onclick: () => save(k, `Marked as: ${t}`) }, t)));
    fill($("log"), c.log.length > 0 && h("details", {}, h("summary", {}, "History"), h("ul", { class: "plain" }, c.log.slice().reverse().map((l) => h("li", {}, `${STATUS[l.verdict]}, ${new Date(l.at * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}`, l.note && h("small", {}, l.note))))));
    fill($("why"), c.why.map((w) => h("li", {}, w))); fill($("todo"), c.todo.map((w) => h("li", {}, w)));
    const pairs = [...new Map(c.path.map((p) => [`${p.cred}|${p.src}`, p])).values()].slice(0, 6);
    fill($("ignore"), h("h2", {}, "Was this expected?"), h("p", { class: "note" }, "If an account does this as part of its job, for example backups, tell TRAIL. Its logins from that machine stop raising suspicion. You can undo this in Settings."),
      h("div", { class: "stack" }, (() => { const sel = h("select", { "aria-label": "Account and machine" }, pairs.map((p, i) => h("option", { value: i }, `${p.cred} from ${p.src}`))); return [sel, h("button", { onclick: async () => { const p = pairs[+sel.value]; try { await post("/api/ignore", { account: p.cred, machine: p.src }); toast(`${p.cred} from ${p.src} is now expected`); } catch (e) { toast(e.message, true); } } }, "Mark as expected")]; })()));
    fill($("steps"), h("table", { class: "steps" }, h("thead", {}, h("tr", {}, ["", "Time", "Account", "From", "To", "What was unusual"].map((t) => h("th", {}, t)))), h("tbody", {}, c.path.map((p, i) => h("tr", { class: p.refused ? "refused" : null, onpointerenter: () => g?.highlightStep(i), onpointerleave: () => g?.highlightStep(-1) },
      h("td", {}, h("span", { class: "n" }, i + 1)), h("td", { class: "t" }, when(p.t)), h("td", { class: "id" }, p.cred), h("td", { class: "id" }, h("button", { class: "link", onclick: () => openMachine(p.src) }, p.src)), h("td", { class: "id" }, h("button", { class: "link", onclick: () => openMachine(p.dst) }, p.dst)), h("td", {}, p.reason, h("small", {}, `${p.kind}${p.refused ? ", refused" : p.ok ? "" : ", failed"}`), store.truth && p.truth && h("span", { class: "tag key" }, icon("flag"), "Attacker")))))), c.steps > c.path.length && h("p", { class: "note" }, `The first ${c.path.length} of ${c.steps} logins are shown.`));
    if (c.swarm) record($("week"), c.watch); else stairs(c);
    if (!g) { members($("pairs"), c); return; }
    if (moved || !g.focus) g.setFocus(c); else if (g.focus) { g.focus.verdict = c.verdict; g.wake(200); }
  };
  load(); const off = on((k, d) => { if (k === "state" || (k === "case" && d.id === id)) load(true); else if (k === "tick" && c?.attack) stop(); else if (k === "theme" && g) g.theme(); else if (k === "network") go("cases"); });
  return () => { off(); hideTip(); };
}

/** Bars on a log scale that rise step by step to the alert line. */
function stairs(c) {
  const p = c.path, W = 1000, H = 236, L = 8, R = 8, T = 34, B = 30, top = Math.max(c.threshold * 3, ...p.map((x) => x.evidence)), y = (v) => H - B - clamp(Math.log10(Math.max(v, 1)) / Math.log10(top), 0, 1) * (H - T - B), w = (W - L - R) / p.length, line = y(c.threshold);
  const say = (v) => { const r = v / c.threshold; return r >= 1 ? times(r) : r >= 0.01 ? `${Math.round(r * 100)}%` : "<1%"; };
  fill($("stairs"), s("svg", { viewBox: `0 0 ${W} ${H}`, class: "stairs", role: "img", "aria-label": "Suspicion after each step, compared with the alert line" },
    s("line", { x1: L, x2: W - R, y1: line, y2: line, class: "thr" }), p.map((x, i) => { const over = x.evidence >= c.threshold, bw = Math.min(w - 6, 74), cx = L + w * (i + 0.5), yy = Math.min(y(x.evidence), H - B - 3); return s("g", { onpointermove: (e) => showTip(e.clientX, e.clientY, h("strong", {}, `Step ${i + 1}: ${x.src} to ${x.dst}`), h("br"), x.reason), onpointerleave: hideTip }, s("rect", { x: L + w * i, y: T, width: w, height: H - T - B, class: "hit" }), s("rect", { x: cx - bw / 2, y: yy, width: bw, height: H - B - yy, rx: 3, class: over ? "over" : "under" }), p.length <= 16 && s("text", { x: cx, y: yy - 8, class: "v" }, say(x.evidence)), (p.length <= 24 || i % 5 === 0) && s("text", { x: cx, y: H - 9, class: "k" }, i + 1)); }),
    s("text", { x: L, y: line - 7, class: "thr-t" }, "Alert line")), h("p", { class: "axis-note" }, "Step number. Labels compare each step with the alert line."));
}
