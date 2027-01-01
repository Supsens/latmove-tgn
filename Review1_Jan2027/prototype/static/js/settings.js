// Settings: how many alerts a day, expected activity, machine names and alert messages.
import { $, h, fill, icon, plural, toast } from "./util.js";
import { get, post } from "./api.js";
import { store, on } from "./store.js";

const STEPS = [1, 2, 3, 5, 10, 15, 20, 30, 50, 75, 100, 200, 500, 1000];
export function open() {
  const page = $("page"); let x = null;
  const save = async (body, msg) => { try { x = await post("/api/settings", body); toast(x.message || msg); } catch (e) { toast(e.message, true); } };
  const limit = () => {
    const el = $("limit"), s = store.s; if (!el) return; if (!s?.network) return fill(el, h("p", { class: "muted" }, "Open a network first."));
    const r = h("input", { type: "range", id: "per-day", min: 0, max: STEPS.length - 1, value: STEPS.findIndex((v) => v >= s.per_day), "aria-label": "Alerts per day", oninput: () => { o.textContent = plural(val(), "alert"); }, onchange: async () => { try { await post("/api/budget", { per_day: val() }); } catch (e) { toast(e.message, true); } } }), val = () => STEPS[+r.value], o = h("output", {}, plural(s.per_day, "alert"));
    fill(el, h("div", { class: "slide" }, r, o), h("p", { class: "note" }, `For ${s.network.name}, this opens ${plural(s.counts.cases, "case")} so far. The limit is a target, not a promise: real days vary.`));
  };
  const rules = () => { const el = $("rules"), l = store.s?.ignore || []; if (!el) return; fill(el, l.length ? h("ul", { class: "rules" }, l.map((r) => h("li", {}, h("span", {}, h("b", {}, r.account), " from ", h("b", {}, r.machine)), h("button", { onclick: async () => { try { await post("/api/ignore", { ...r, remove: true }); toast("TRAIL watches this activity again"); } catch (e) { toast(e.message, true); } } }, "Watch again")))) : h("p", { class: "muted" }, "Nothing is marked as expected. You can do this on a case page.")); };
  fill(page, h("header", { class: "page-head" }, h("h1", {}, "Settings")),
    h("div", { class: "two" }, h("section", { class: "panel" }, h("h2", {}, "How many alerts can you check in a day?"), h("p", { class: "note" }, "A higher number lowers the alert line, so TRAIL catches more and raises more false alarms."), h("div", { id: "limit" })), h("section", { class: "panel" }, h("h2", {}, "Expected activity"), h("div", { id: "rules" })),
      h("section", { class: "panel" }, h("h2", {}, "Machine names"), h("p", { class: "note" }, "Some logs contain only addresses. Write one address and name per line. Used for the next import and for live logins."), h("textarea", { id: "names", rows: 6, placeholder: "10.0.0.5 FILE-SERVER\n10.0.0.6 MAIL" }), h("button", { onclick: () => save({ names: $("names").value }, "Names saved") }, "Save names")),
      h("section", { class: "panel" }, h("h2", {}, "Alert messages"), h("p", { class: "note" }, "Paste a webhook address from Slack, Teams or Discord. TRAIL posts a short message when live logins open a case. The message names the machine and account, so it leaves this computer."), h("input", { id: "hook", type: "url", placeholder: "https://…", "aria-label": "Webhook address" }), h("div", { class: "row left" }, h("button", { onclick: () => save({ webhook: $("hook").value }, $("hook").value ? "Alert messages are on" : "Alert messages are off") }, "Save"), h("button", { onclick: () => save({ webhook: $("hook").value, test: true }) }, "Save and send a test")))),
    h("p", { class: "muted", id: "where" }));
  limit(); rules(); get("/api/settings").then((v) => { x = v; if (!$("names")) return; $("names").value = v.names; $("hook").value = v.webhook; $("where").textContent = `Your networks, notes and settings are stored in ${v.folder}`; }).catch((e) => toast(e.message, true));
  return on((k) => { if (k === "state" || k === "network") { if (document.activeElement?.id !== "per-day" || k === "network") limit(); else { const p = $("limit").querySelector("p"); if (p) p.textContent = `For ${store.s.network.name}, this opens ${plural(store.s.counts.cases, "case")} so far. The limit is a target, not a promise: real days vary.`; } rules(); } });
}
