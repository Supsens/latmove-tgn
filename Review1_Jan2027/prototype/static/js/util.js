// Small helpers. All text goes through text nodes, never innerHTML: log fields are untrusted.
export const $ = (id) => document.getElementById(id);

const SVG = "http://www.w3.org/2000/svg";

function build(el, props, kids) {
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "style") for (const [p, x] of Object.entries(v)) el.style.setProperty(p, x);
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat(Infinity)) if (c != null && c !== false) el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return el;
}
export const h = (tag, props, ...kids) => build(document.createElement(tag), props, kids);
export const s = (tag, props, ...kids) => build(document.createElementNS(SVG, tag), props, kids);

/** Replace an element's children; null and false are skipped. */
export const fill = (el, ...kids) => { el.replaceChildren(); return build(el, null, kids); };

const ICONS = {
  play: ["M7 4.5v15l12-7.5z", 1],
  pause: ["M6.5 4.5h4v15h-4zM13.5 4.5h4v15h-4z", 1],
  reset: ["M4.5 12a7.5 7.5 0 1 0 2.4-5.5M4.5 4v4.5H9"],
  upload: ["M12 15.5V4.5M7.5 8.5 12 4l4.5 4.5M4.5 15v4.5h15V15"],
  theme: ["M12 3.5a8.5 8.5 0 1 0 0 17zM12 3.5a8.5 8.5 0 0 1 0 17"],
  bolt: ["M13 3 5 13.5h6L10 21l8-10.5h-6z", 1],
  close: ["M6 6l12 12M18 6 6 18"],
  check: ["M4.5 12.5l5 5 10-11"],
  alert: ["M12 4 2.8 20h18.4zM12 10v4.5M12 17.2v.1"],
  eye: ["M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z"],
  arrow: ["M4 12h15M13.5 6.5 19 12l-5.5 5.5"],
  flag: ["M12 3 21 12 12 21 3 12z", 1],
  star: ["M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z", 1],
  map: ["M5 7.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM19 13a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM7 20.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM6.9 6.300l10.2 4M17.3 12.2 8.8 17.4"],
  cases: ["M3.5 7.5a2 2 0 0 1 2-2h3.700l2 2.5h7.300a2 2 0 0 1 2 2v7.500a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2zM12 11v3.200M12 16.500v.1"],
  machine: ["M4 5h16v11H4zM9 20h6M12 16v4"],
  data: ["M4.5 6.500c0-1.7 3.4-3 7.5-3s7.5 1.3 7.5 3-3.4 3-7.5 3-7.5-1.3-7.5-3zM4.5 6.500v11c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3v-11M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"],
  chart: ["M4 20V4M4 20h16M8.5 16.500v-5M13 16.500v-9M17.5 16.500v-7"],
  route: ["M6 19.500a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM18 8.500a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 17.500h7a3.5 3.5 0 0 0 0-7H9.500a3 3 0 0 1 0-6H16"],
  gear: ["M4 7h9M17 7h3M4 17h3M11 17h9M15 9.300a2.3 2.3 0 1 0 0-4.6 2.3 2.3 0 0 0 0 4.600zM9 19.300a2.3 2.3 0 1 0 0-4.6 2.3 2.3 0 0 0 0 4.600z"],
  search: ["M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13zM15.5 15.5 20 20"],
  download: ["M12 4v11M7.5 11l4.5 4.5 4.5-4.500M4.5 19.500h15"],
  page: ["M6.5 3.500h7.500l4 4v13h-11.500zM14 3.500v4h4M9.5 12.500h5M9.5 16h5"],
  trash: ["M5 7h14M9.5 7V4.500h5V7M7 7l.8 12.500h8.400L17 7"],
  back: ["M20 12H5M10.5 6.5 5 12l5.5 5.5"],
  copy: ["M8.5 8.500h11v11h-11zM15.5 8.500v-4h-11v11h4"],
  next: ["M5.5 5v14l9-7zM17.5 5v14", 0],
  hand: ["M8.5 3.500h7l5 5v7l-5 5h-7l-5-5v-7zM8 12h8"],
};
export function icon(name) {
  const [d, solid] = ICONS[name];
  return s("svg", { viewBox: "0 0 24 24", class: "icon", "aria-hidden": "true", fill: solid ? "currentColor" : "none", stroke: "currentColor",
    "stroke-width": solid ? 1 : 2.2, "stroke-linecap": "round", "stroke-linejoin": "round" }, s("path", { d }));
}

// ---------- numbers and times ----------
const int = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const SUP = "⁰¹²³⁴⁵⁶⁷⁸⁹";
export const ok = (x) => typeof x === "number" && Number.isFinite(x);
export function num(x) {
  if (!ok(x)) return x === Infinity ? "very large" : "–";
  const a = Math.abs(x);
  if (a >= 1e15) { const e = Math.floor(Math.log10(a)); return `${(x / 10 ** e).toFixed(1)} × 10${String(e).replace(/\d/g, (d) => SUP[d])}`; }
  if (a >= 1e7) return compact.format(x);
  if (a < 10 && !Number.isInteger(x)) return x.toFixed(1);
  return int.format(x);
}
export const short = (x) => (ok(x) && Math.abs(x) >= 1e5 && Math.abs(x) < 1e15 ? compact.format(x) : num(x));
export const plural = (n, one, many = one + "s") => `${num(n)} ${n === 1 ? one : many}`;
const two = (n) => String(n).padStart(2, "0");
export function clock(t) {
  if (!ok(t)) return "–";
  const x = Math.max(0, Math.floor(t)), r = x % 86400;
  return `Day ${Math.floor(x / 86400) + 1} ${two(Math.floor(r / 3600))}:${two(Math.floor(r / 60) % 60)}:${two(r % 60)}`;
}
export function span(sec) {
  if (!ok(sec)) return "–";
  const x = Math.max(0, Math.round(sec));
  if (x < 60) return `${x} sec`;
  if (x < 3600) return `${Math.round(x / 60)} min`;
  const m = Math.round(x / 60), d = Math.floor(m / 1440), hr = Math.floor((m % 1440) / 60), mm = m % 60;
  if (d) return `${plural(d, "day")}${hr ? ` ${hr} h` : ""}`;
  return `${hr} h${mm ? ` ${mm} min` : ""}`;
}
export const mid = (id, n = 18) => { const t = String(id ?? "–"); return t.length <= n ? t : `${t.slice(0, Math.ceil(n * 0.6) - 1)}…${t.slice(-Math.floor(n * 0.4))}`; };
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
/** Position of an evidence value on a log scale from 1 (0) to max (1). */
export const logPos = (x, max) => (x === Infinity ? 1 : !ok(x) || x <= 1 ? 0 : clamp(Math.log10(x) / Math.log10(Math.max(max, 10)), 0, 1));
export const idText = (id, n) => h("span", { class: "id", "data-tip": String(id ?? "").length > n ? String(id) : null }, mid(id, n));

// ---------- tooltip (data-tip, pointer and keyboard) ----------
export function showTip(x, y, ...kids) {
  const el = $("tip");
  el.replaceChildren(...kids);
  el.hidden = false;
  const r = el.getBoundingClientRect();
  el.style.left = `${clamp(x + 14, 8, innerWidth - r.width - 8)}px`;
  el.style.top = `${y + 18 + r.height > innerHeight - 8 ? Math.max(8, y - r.height - 12) : y + 18}px`;
}
export const hideTip = () => { $("tip").hidden = true; };
export function wireTips() {
  const find = (e) => e.target instanceof Element && e.target.closest("[data-tip]");
  document.addEventListener("pointerover", (e) => { const t = find(e); if (t) showTip(e.clientX, e.clientY, t.dataset.tip); });
  document.addEventListener("pointerout", (e) => { if (find(e)) hideTip(); });
  document.addEventListener("focusin", (e) => {
    const t = find(e);
    if (t && e.target.matches(":focus-visible")) { const r = t.getBoundingClientRect(); showTip(r.left, r.bottom - 10, t.dataset.tip); }
  });
  document.addEventListener("focusout", hideTip);
  document.addEventListener("pointerdown", hideTip);
}

export function toast(text, bad = false) {
  const el = h("div", { class: `toast${bad ? " bad" : ""}` }, icon(bad ? "alert" : "check"), h("span", {}, text));
  $("toasts").append(el);
  while ($("toasts").children.length > 3) $("toasts").firstChild.remove();
  setTimeout(() => el.remove(), bad ? 7000 : 3500);
}
