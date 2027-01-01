// The drill dialog: plan an attack on copies of the log and watch whether TRAIL catches it.
import { $, h, fill, icon, toast, plural } from "./util.js";
import { get, post } from "./api.js";
import { go } from "./store.js";

let who = "one";
export async function openAttack() {
  const d = $("dialog"); let kinds;
  try { kinds = await get("/api/strategies"); } catch (e) { return toast(e.message, true); }
  const slide = (id, min, max, value, unit) => { const out = h("output", {}, plural(value, unit)), x = h("input", { type: "range", id, min, max, value, oninput: () => { out.textContent = plural(+x.value, unit); } }); return [x, out]; };
  const list = (id, l, v) => h("select", { id }, l.map(([a, t]) => h("option", { value: a, selected: a === v }, t))), val = (id) => +d.querySelector(`#${id}`).value, fail = h("p", { class: "fail", role: "alert" });
  const field = (t, ...x) => h("label", {}, h("span", {}, t), x);
  const radios = (l, pick) => h("div", { class: "kinds" }, l.map((k) => h("label", {}, h("input", { type: "radio", name: who, value: k.id, checked: k.id === pick }), h("span", {}, h("b", {}, k.name), h("small", {}, k.blurb)))));
  const send = async (e) => {
    e.preventDefault(); const b = e.submitter; b.disabled = true; fill(fail); const kind = d.querySelector("input[type=radio]:checked").value;
    try { await post("/api/inject", who === "swarm" ? { strategy: "swarm", share: kind, agents: val("agents"), each: val("each"), minutes: val("minutes") } : { strategy: kind, hops: val("hops"), gap: val("gap"), start: d.querySelector("#from").value.trim() || null }); d.close(); go("overview"); }
    catch (x) { fill(fail, x.message); } finally { b.disabled = false; }
  };
  const draw = () => fill(d, h("form", { onsubmit: send }, h("header", {}, h("h2", {}, "Simulate an attack"), h("button", { type: "button", class: "ghost square", "aria-label": "Close", onclick: () => d.close() }, icon("close"))),
    h("p", { class: "note" }, "TRAIL adds a made-up attack to the logins on screen. Nothing touches the real network. The detector is not told."),
    h("div", { class: "seg who", role: "group", "aria-label": "Who attacks" }, [["one", "One intruder"], ["swarm", "Swarm of AI agents"]].map(([k, t]) => h("button", { type: "button", id: `who-${k}`, "aria-pressed": String(who === k), onclick: () => { who = k; draw(); } }, t))),
    who === "swarm" ? [h("fieldset", {}, h("legend", {}, "How the agents log in"), radios(kinds.swarm, "message_board")), h("div", { class: "fields" }, field("Agents", slide("agents", 4, 48, 24, "agent")), field("Logins by each agent", list("each", [[1, "1 login"], [2, "2 logins"], [3, "3 logins"]], 2)), field("All of them within", list("minutes", [[5, "5 minutes"], [10, "10 minutes"], [30, "30 minutes"], [180, "3 hours"]], 10)))] :
      [h("fieldset", {}, h("legend", {}, "How the intruder moves"), radios(kinds.one, "credential_switch")), h("div", { class: "fields" }, field("Machines to cross", slide("hops", 2, 8, 7, "machine")), field("Time between steps", list("gap", [[30, "30 seconds"], [120, "2 minutes"], [600, "10 minutes"], [3600, "1 hour"]], 120)), field("First machine (optional)", h("input", { id: "from", placeholder: "Let TRAIL choose", autocomplete: "off" })))], fail,
    h("footer", {}, h("button", { type: "button", onclick: () => d.close() }, "Cancel"), h("button", { id: "launch", class: "danger" }, icon("bolt"), who === "swarm" ? "Start the swarm" : "Start the attack"))));
  draw(); d.showModal();
}
