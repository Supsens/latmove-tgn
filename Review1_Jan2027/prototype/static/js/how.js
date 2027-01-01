// How it works: the idea in one picture, then the pipeline built from /api/model.
import { $, h, s, fill, num } from "./util.js";
import { get } from "./api.js";

/** Illustration only: heights are drawn, not measured. */
function idea() {
  const W = 1120, H = 236, xs = [90, 325, 560, 795, 1030], base = 158, up = [14, 30, 50, 104], line = base - 84;
  const at = (i) => (xs[i] + xs[i + 1]) / 2;
  return h("figure", { class: "idea" },
    s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Four odd logins in a row. Each adds evidence, and together they cross the line, so a case opens." },
      s("line", { x1: 40, x2: W - 10, y1: line, y2: line, class: "thr" }), s("text", { x: 40, y: line - 10, class: "lab" }, "Line set by your alerts per day"),
      up.map((u, i) => { const over = base - u < line; return s("g", {}, s("rect", { x: at(i) - 14, y: base - u - 20, width: 28, height: u, rx: 4, class: over ? "over" : "warm" }), over && s("text", { x: at(i) + 26, y: base - u - 6, class: "lab strong" }, "Case opens")); }),
      xs.slice(0, -1).map((x, i) => s("g", {}, s("line", { x1: x + 24, x2: xs[i + 1] - 34, y1: base, y2: base, class: "hop" }), s("path", { d: `M${xs[i + 1] - 24} ${base}l-13-7v14z`, class: "head" }), s("text", { x: at(i), y: base + 24, class: "lab mid" }, `odd login ${i + 1}`))),
      xs.map((x, i) => s("g", {}, s("circle", { cx: x, cy: base, r: 17, class: "node" }), s("text", { x, y: base + 48, class: "lab mid strong" }, ["First machine", "Machine B", "Machine C", "Machine D", "Target"][i])))),
    h("figcaption", {}, "Each login alone is only a little odd. Evidence travels with the attacker, so the whole trail stands out. This is a drawing, not data."));
}

export async function open() {
  const el = $("page");
  fill(el, h("p", { class: "empty" }, "Loading…"));
  let m;
  try { m = await get("/api/model"); } catch (e) { fill(el, h("p", { class: "empty" }, h("strong", {}, "The model details could not be loaded"), e.message)); return; }
  const mods = m.modules || [];
  const fact = (k, v) => v != null && v !== "" && h("div", {}, h("dt", {}, k), h("dd", {}, v));
  fill(el, h("div", { class: "wrap" },
    h("header", { class: "page-head" }, h("h1", {}, "How it works"), h("p", {}, "TRAIL watches every login, notices the odd ones, and follows them from machine to machine.")),
    idea(),
    h("h2", {}, "What happens to each login"),
    mods.length ? h("ol", { class: "pipe" }, mods.map((x, i) => h("li", {}, h("div", { class: "n" }, i + 1), h("h3", {}, x.name.replace(/^\d+\.\s*/, "")), h("p", {}, x.what), h("p", { class: "why" }, h("strong", {}, "Why it is needed"), x.why)))) : h("p", { class: "empty" }, "No modules found."),
    h("h2", {}, "When there is no trail: the swarm watch"),
    h("p", { class: "note" }, "A swarm of AI agents can split one attack. Each agent logs in once or twice with its own stolen account, so no trail forms. In July 2026, test agents of OpenAI got into Hugging Face and shared stolen keys on a message board of their own. The swarm watch looks at the whole network instead."),
    h("ol", { class: "pipe" }, [["Count", "Counts unusual logins that come within 30 minutes, if all their machines and accounts are different. A second counter looks for one account that appears on many machines.", "Single logins of a swarm look almost normal. Many at the same time do not."],
      ["Compare with the record", "Takes the 72 hours of the last week with about the same traffic. An alarm needs a new record. Drills and attacks that you confirm are left out, so one attack does not hide the next.", "Nights are compared with nights. Without an attack, chance gives at most about 0.66 false alarms a day, for any number of agents."],
      ["Stop", "Shows which accounts to lock, asks for a second factor on unusual logins, and says what this costs normal users.", "A swarm is fast. Agents that nobody has seen yet must be stopped too."]].map(([t, x, y], i) => h("li", {}, h("div", { class: "n" }, i + 1), h("h3", {}, t), h("p", {}, x), h("p", { class: "why" }, h("strong", {}, "Why it is needed"), y)))),
    h("h2", {}, "The model in use"),
    h("dl", { class: "model" }, fact("Model", m.name), fact("Learned numbers (parameters)", typeof m.parameters === "number" ? num(m.parameters) : m.parameters), fact("Runs on", m.device), fact("Trained on", m.trained_on))));
}
