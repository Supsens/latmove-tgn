// The drill dialog: plan an attack on copies of the log and watch whether TRAIL catches it.
import { $, h, fill, icon, toast, plural } from "./util.js";
import { get, post } from "./api.js";
import { go } from "./store.js";

const PICK = "admin_theft";
export async function openAttack() {
  const d = $("dialog"); let kinds;
  try { kinds = await get("/api/strategies"); } catch (e) { return toast(e.message, true); }
  const hops = h("input", { type: "range", min: 2, max: 8, value: 7, id: "hops", oninput: () => { out.textContent = plural(+hops.value, "machine"); } }), out = h("output", {}, "7 machines");
  const gap = h("select", { id: "gap" }, [[30, "30 seconds"], [120, "2 minutes"], [600, "10 minutes"], [3600, "1 hour"]].map(([v, t]) => h("option", { value: v, selected: v === 120 }, t)));
  const start = h("input", { id: "from", placeholder: "Let TRAIL choose", autocomplete: "off" }), fail = h("p", { class: "fail", role: "alert" });
  const send = async (e) => {
    e.preventDefault(); const b = e.submitter; b.disabled = true; fill(fail);
    try { await post("/api/inject", { strategy: d.querySelector("input[name=kind]:checked").value, hops: +hops.value, gap: +gap.value, start: start.value.trim() || null }); d.close(); go("overview"); }
    catch (x) { fill(fail, x.message); } finally { b.disabled = false; }
  };
  fill(d, h("form", { onsubmit: send }, h("header", {}, h("h2", {}, "Simulate an attack"), h("button", { type: "button", class: "ghost square", "aria-label": "Close", onclick: () => d.close() }, icon("close"))),
    h("p", { class: "note" }, "TRAIL adds a made-up attack to the logins on screen. Nothing touches the real network. The detector is not told."),
    h("fieldset", {}, h("legend", {}, "How the intruder moves"), h("div", { class: "kinds" }, kinds.map((k) => h("label", {}, h("input", { type: "radio", name: "kind", value: k.id, checked: k.id === PICK }), h("span", {}, h("b", {}, k.name), h("small", {}, k.blurb)))))),
    h("div", { class: "fields" }, h("label", {}, h("span", {}, "Machines to cross"), hops, out), h("label", {}, h("span", {}, "Time between steps"), gap), h("label", {}, h("span", {}, "First machine (optional)"), start)), fail,
    h("footer", {}, h("button", { type: "button", onclick: () => d.close() }, "Cancel"), h("button", { id: "launch", class: "danger" }, icon("bolt"), "Start the attack"))));
  d.showModal();
}
