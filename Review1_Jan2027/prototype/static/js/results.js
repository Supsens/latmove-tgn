// Results tab: every section is a table, with a bar chart beside it when the backend names a column to draw.
import { $, h, fill, icon, num, showTip, hideTip } from "./util.js";
import { get } from "./api.js";

const first = (v) => { if (typeof v === "number") return Number.isFinite(v) ? v : null; const m = /^\s*[<>≈~]?\s*(-?\d[\d,]*\.?\d*(?:e-?\d+)?)/i.exec(String(v ?? "")); return m ? parseFloat(m[1].replace(/,/g, "")) : null; };
const show = (v) => (v == null || v === "" ? "–" : typeof v === "number" ? (Number.isInteger(v) || Math.abs(v) >= 1000 ? num(v) : String(+v.toPrecision(4))) : typeof v === "boolean" ? (v ? "Yes" : "No") : String(v));

/** chart: true, a column name, a column number, {value, label}, or a list of these. */
function specs(sec) {
  const cols = sec.columns || [], idx = (x) => (typeof x === "number" ? x : cols.indexOf(x));
  const one = (c) => {
    if (c === true) return { v: cols.findIndex((_, i) => i && (sec.rows || []).some((r) => typeof r[i] === "number")), l: 0 };
    if (c && typeof c === "object") return { v: idx(c.value ?? c.y ?? c.column), l: Math.max(0, idx(c.label ?? c.x ?? 0)), title: c.title };
    return { v: idx(c), l: 0 };
  };
  if (sec.chart == null || sec.chart === false) return [];
  return (Array.isArray(sec.chart) ? sec.chart : [sec.chart]).map(one).filter((x) => x.v >= 0 && x.v < cols.length);
}

function chart(sec, { v, l, title }) {
  const rows = (sec.rows || []).map((r, i) => ({ r, i, x: first(r[v]) })), xs = rows.map((d) => d.x ?? 0);
  const lo = Math.min(0, ...xs), hi = Math.max(0, ...xs), w = hi - lo || 1;
  return h("figure", { class: "chart" }, h("figcaption", {}, title || sec.columns[v]),
    rows.map(({ r, i, x }) => {
      const best = i === sec.best_row;
      const tip = (e) => { const b = e.currentTarget.getBoundingClientRect(); showTip(e.clientX || b.left + 120, e.clientY || b.bottom - 12, h("strong", {}, show(r[v])), ` ${sec.columns[v]}`, h("br"), show(r[l])); };
      return h("div", { class: `hbar${best ? " best" : ""}`, tabindex: 0, onpointermove: tip, onpointerleave: hideTip, onfocus: tip, onblur: hideTip },
        h("span", { class: "name" }, best && icon("star"), show(r[l])),
        h("span", { class: "track" }, x != null && h("i", { style: { left: `${((Math.min(x, 0) - lo) / w) * 100}%`, width: `${(Math.abs(x) / w) * 100}%` } }),
          h("b", { style: { left: `${((Math.max(x ?? 0, 0) - lo) / w) * 100}%` } }, show(r[v]))));
    }));
}

function section(sec) {
  const cols = sec.columns || [], rows = sec.rows || [], right = cols.map((_, c) => c > 0 && rows.some((r) => r[c] != null) && rows.every((r) => r[c] == null || first(r[c]) != null));
  const charts = specs(sec);
  return h("article", { class: `panel${charts.length ? " with-chart" : ""}` }, h("h2", {}, sec.title), sec.note && h("p", { class: "note" }, sec.note),
    h("div", { class: "split" }, charts.length > 0 && h("div", { class: "charts" }, charts.map((c) => chart(sec, c))),
      h("div", { class: "table" }, rows.length ? h("table", {}, h("thead", {}, h("tr", {}, cols.map((c, i) => h("th", { scope: "col", class: right[i] ? "num" : null }, c)))),
        h("tbody", {}, rows.map((r, i) => h("tr", { class: i === sec.best_row ? "best" : null }, cols.map((_, c) => h(c ? "td" : "th", { class: right[c] ? "num" : null, scope: c ? null : "row" }, show(r[c]), !c && i === sec.best_row && h("span", { class: "tag best" }, icon("star"), "Best"))))))) : h("p", { class: "empty" }, "No rows yet."))));
}

export async function open() {
  const el = $("page");
  fill(el, h("p", { class: "empty" }, "Loading the results…"));
  let data;
  try { data = await get("/api/results"); } catch (e) { fill(el, h("p", { class: "empty" }, h("strong", {}, "The results could not be loaded"), e.message)); return; }
  const list = data.sections || [];
  fill(el, h("div", { class: "wrap" }, h("header", { class: "page-head" }, h("h1", {}, "Model results"), h("p", {}, "How TRAIL did in our experiments, next to other methods. These numbers come from the research runs, not from the network on screen.")), list.length ? list.map(section) : h("p", { class: "empty" }, h("strong", {}, "No results yet"), "They appear here once the experiments have been run.")));
}
