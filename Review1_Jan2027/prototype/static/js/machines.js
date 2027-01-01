// All machines, strangest first, and a side panel with the habits of one machine.
import { $, h, fill, icon, num, mid, toast, plural } from "./util.js";
import { get } from "./api.js";
import { on, when, store } from "./store.js";
import { closeDrawer } from "./main.js";

let q = "", last = 0;
export function open() {
  let timer; const box = h("input", { type: "search", placeholder: "Search machines", "aria-label": "Search machines", value: q, oninput: () => { q = box.value; clearTimeout(timer); timer = setTimeout(list, 200); } });
  fill($("page"), h("header", { class: "page-head" }, h("h1", {}, "Machines"), h("p", {}, "Sorted by their most unusual login. Look at the first few every day, even when no case is open.")), h("div", { class: "tools" }, h("label", { class: "find" }, icon("search"), box), h("span", { id: "m-count", class: "muted" })), h("section", { class: "panel flush", id: "m-list" }));
  list(); return on((k) => { if (k === "network" || k === "state" || (k === "tick" && performance.now() - last > 2000)) list(); });
}
async function list() {
  last = performance.now(); let d; try { d = await get(`/api/machines?q=${encodeURIComponent(q)}`); } catch { return fill($("m-list"), h("p", { class: "empty" }, "Open a network first.")); }
  const el = $("m-list"); if (!el) return; $("m-count").textContent = `${plural(d.total, "machine")}${d.total > d.rows.length ? `, first ${d.rows.length} shown` : ""}`;
  fill(el, d.rows.length ? h("table", {}, h("thead", {}, h("tr", {}, ["", "Machine", "Most unusual login", "When", "Logins out", "Logins in"].map((t, i) => h("th", { class: i > 3 ? "num" : null }, t)))), h("tbody", {}, d.rows.map((r, i) => h("tr", { onclick: () => openMachine(r.host) }, h("td", { class: "rank" }, i + 1), h("td", { class: "id" }, h("button", { class: "link", onclick: (e) => { e.stopPropagation(); openMachine(r.host); } }, mid(r.host, 30)), r.cases > 0 && h("span", { class: "tag s-open" }, plural(r.cases, "case"))), h("td", {}, r.reason || h("span", { class: "muted" }, "Only receives logins")), h("td", { class: "t" }, r.t == null ? "" : when(r.t)), h("td", { class: "num" }, num(r.out)), h("td", { class: "num" }, num(r.into)))))) : h("p", { class: "empty" }, q ? "No machine has this name." : "No logins checked yet. Press Play on the Overview page."));
}

export async function openMachine(name) {
  let m; try { m = await get(`/api/machine?name=${encodeURIComponent(name)}`); } catch (e) { return toast(e.message, true); }
  const d = $("drawer"), bars = (l, none) => { const t = Math.max(...l.map((x) => x.count), 1); return l.length ? h("ul", { class: "bars" }, l.map((x) => h("li", {}, h("span", {}, mid(x.id, 26)), h("i", { style: { width: `${(x.count / t) * 100}%` } }), h("b", {}, num(x.count))))) : h("p", { class: "muted" }, none); };
  fill(d, h("header", {}, h("div", {}, h("small", {}, "Machine"), h("h2", {}, name)), h("button", { class: "ghost square", "aria-label": "Close", onclick: closeDrawer }, icon("close"))),
    h("div", { class: "pair" }, h("div", {}, h("b", {}, num(m.logins_out)), "logins out"), h("div", {}, h("b", {}, num(m.logins_in)), "logins in")),
    m.cases.length > 0 && [h("h3", {}, "Cases"), h("ul", { class: "plain" }, m.cases.map((c) => h("li", {}, h("a", { href: `#/case/${encodeURIComponent(c.id)}` }, c.title))))],
    m.odd && [h("h3", {}, "Most unusual login"), h("p", {}, m.odd)],
    h("h3", {}, "Where it usually goes"), bars(m.usual_destinations, "It made no logins in the learning period."), h("h3", {}, "Who usually uses it"), bars(m.usual_credentials, "No account used it in the learning period."),
    h("h3", {}, "Latest logins"), m.recent.length ? h("ul", { class: "recent" }, m.recent.map((e) => h("li", {}, h("span", {}, when(e.t)), h("b", {}, `${mid(e.src, 16)} → ${mid(e.dst, 16)}`), h("small", {}, `${e.cred}, ${e.kind}${e.ok ? "" : ", failed"}`)))) : h("p", { class: "muted" }, "None checked yet."));
  d.hidden = false; d.querySelector("button").focus();
}
