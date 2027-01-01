// Data sources: import a log, watch live logins, and manage networks.
import { $, h, fill, icon, num, plural, toast } from "./util.js";
import { get, post, del, importLogs } from "./api.js";
import { store, on, when } from "./store.js";
import { open as show, refreshNets } from "./main.js";

const EXAMPLES = [["picodomain_zeek.zip", "PicoDomain, a real test network", "Six machines, three days, attacked by a real red team. Too small to raise an alarm, so look at the strangest machines."], ["office_logins.csv", "Made-up office", "38 machines and one planted attack, which opens a case. Also shows the CSV form."]];
let result = null, token = "";

export function open() {
  const input = h("input", { type: "file", id: "file", multiple: true, class: "sr", accept: ".csv,.tsv,.txt,.log,.json,.jsonl,.ndjson,.xml,.evtx,.zip,.gz", onchange: () => { send([...input.files]); input.value = ""; } });
  const drop = h("label", { class: "drop", for: "file", ondragover: (e) => { e.preventDefault(); drop.classList.add("over"); }, ondragleave: () => drop.classList.remove("over"), ondrop: (e) => { e.preventDefault(); drop.classList.remove("over"); send([...e.dataTransfer.files]); } }, icon("upload"), h("b", {}, "Drop log files here, or click to choose"), h("span", {}, "Up to 400 MB. Several files and zip files are fine."));
  fill($("page"), h("header", { class: "page-head" }, h("h1", {}, "Data sources"), h("p", {}, "Give TRAIL your login records. Everything stays on this computer.")),
    h("div", { class: "two" }, h("section", { class: "panel" }, h("h2", {}, "Import a log"), h("p", { class: "note" }, "TRAIL learns what is normal from the first 60% of the log and checks the rest. A week or more works best."), input, drop, h("div", { id: "job" }), h("div", { id: "result" }),
      h("details", {}, h("summary", {}, "Which files work?"), h("ul", { class: "plain" }, [["Windows", "Security log as .evtx, XML or CSV (logins 4624 and 4625)"], ["Log tools", "Exports from Splunk, Elastic, Winlogbeat or Sentinel, as CSV or JSON"], ["Linux", "auth.log or secure (SSH logins)"], ["Zeek", "kerberos, ntlm, rdp and ssh logs"], ["Anything else", "A CSV with time, user, source and destination columns"]].map(([a, b]) => h("li", {}, h("b", {}, a), ": ", b)))),
      h("h3", {}, "No log at hand? Try one of these"), h("div", { class: "examples" }, EXAMPLES.map(([f, n, t]) => h("button", { "data-example": f, onclick: () => example(f, n) }, h("b", {}, n), h("small", {}, t))))),
    h("section", { class: "panel", id: "live" })), h("section", { class: "panel flush" }, h("h2", {}, "Networks"), h("div", { id: "nets" })));
  job(store.s?.job); outcome(); live(); nets(); get("/api/settings").then((x) => { token = x; live(); }).catch(() => {});
  return on((k, d) => { if (k === "job") job(d); else if (k === "state" || k === "network") { live(); if (k === "network") nets(); } });
}
async function example(f, n) { try { const r = await fetch(`/examples/${f}`); if (!r.ok) throw new Error("The example file is missing."); send([new File([await r.blob()], f)], n); } catch (e) { toast(e.message, true); } }
async function send(files, name) {
  if (!files.length) return; result = null; outcome(); job({ share: 0, text: "Copying the file" });
  try { const r = await importLogs(files, name); result = { ok: true, ...r.report, name: r.state.network.name, cases: r.state.cases.length }; await refreshNets(); nets(); } catch (e) { result = { ok: false, text: e.message }; }
  job(null); outcome();
}
function job(j) { const el = $("job"); if (el) fill(el, j && h("div", { class: "job", role: "status" }, h("span", {}, j.text), h("progress", { max: 1, value: j.share }))); }
function outcome() {
  const el = $("result"), r = result; if (!el) return; if (!r) return fill(el);
  if (!r.ok) return fill(el, h("div", { class: "box bad", role: "alert" }, h("b", {}, "This log could not be used"), h("p", {}, r.text)));
  const real = r.start > 1e8, d = (t) => new Date(t * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
  fill(el, h("div", { class: "box good" }, h("b", {}, `${r.name} is ready`), h("p", {}, `${num(r.used)} logins, ${plural(r.machines, "machine")}, ${plural(r.accounts, "account")}${real ? `, from ${d(r.start)} to ${d(r.end)}` : ""}.`),
    r.skipped.length > 0 && h("details", {}, h("summary", {}, `${num(r.skipped.reduce((a, x) => a + x.count, 0))} records were not used`), h("ul", { class: "plain" }, r.skipped.map((x) => h("li", {}, `${num(x.count)}: ${x.why}`)))),
    r.unnamed > 0 && h("p", {}, `${plural(r.unnamed, "machine")} ${r.unnamed === 1 ? "has" : "have"} only an address. Add names in Settings, then import again.`), (r.problems || []).map((p) => h("p", {}, p)), h("a", { class: "button primary", href: "#/overview" }, "See what TRAIL found")));
}

function live() {
  const el = $("live"), t = store.s; if (!el || !t) return; const l = t.live, n = t.network, x = token || {}, can = n?.own && n.epoch0 != null;
  const act = (path, body, msg) => async (e) => { const b = e.currentTarget; b.disabled = true; try { await post(path, body); toast(msg); await refreshNets(); nets(); } catch (er) { toast(er.message, true); } finally { b.disabled = false; } };
  const cmd = `powershell -ExecutionPolicy Bypass -File "${x.collector || "collector\\trail-collector.ps1"}" -Url http://127.0.0.1:${x.port || 8070} -Token ${x.token || "…"}`;
  fill(el, h("h2", {}, "Watch live logins"), h("p", { class: "note" }, "The collector is a small script that reads the Windows Security log and sends new logins to TRAIL every 15 seconds."),
    l.network ? h("div", { class: "box good" }, h("b", {}, "Live watching is on"), h("p", {}, l.received ? `${num(l.received)} logins received since TRAIL started.` : "Waiting for the first login. Start the collector below."), h("button", { onclick: act("/api/live/stop", {}, "Live watching is off") }, "Stop watching")) :
      h("div", { class: "box" }, h("b", {}, "Live watching is off"), h("p", {}, can ? `New logins can be added to ${n.name}.` : "Import a log of your network first. Or start the collector: TRAIL saves the logins until it has enough to learn from."),
        can && h("button", { class: "primary", id: "live-on", onclick: act("/api/live/start", { network: n.id }, "Live watching is on") }, `Watch ${n.name}`),
        l.waiting > 0 && h("div", {}, h("p", {}, `${num(l.waiting)} logins are waiting. ${num(l.minimum)} are needed.`), h("progress", { max: l.minimum, value: Math.min(l.waiting, l.minimum) }), h("button", { disabled: l.waiting < l.minimum, onclick: act("/api/live/start", { network: "inbox" }, "TRAIL learned your network") }, "Learn from these logins"))),
    h("h3", {}, "Start the collector"), h("ol", { class: "plain" }, h("li", {}, "Open PowerShell as administrator. Windows protects the Security log."), h("li", {}, "Run this command. Best on a domain controller, or on the computer that collects events.")),
    h("div", { class: "cmd" }, h("code", {}, cmd), h("button", { class: "square", "aria-label": "Copy the command", "data-tip": "Copy", onclick: async () => { await navigator.clipboard.writeText(cmd); toast("Command copied"); } }, icon("copy"))),
    h("p", { class: "note" }, "The command contains a secret token. Share it only with people who run TRAIL. Any other tool can send logins too: see API.md."));
}
async function nets() {
  const l = await refreshNets(), el = $("nets"); if (!el) return;
  fill(el, h("table", {}, h("thead", {}, h("tr", {}, ["Name", "About", "Logins", ""].map((t, i) => h("th", { class: i === 2 ? "num" : null }, t)))), h("tbody", {}, l.map((n) => h("tr", {}, h("td", {}, h("b", {}, n.name), n.id === store.s?.network?.id && h("span", { class: "tag" }, "On screen")), h("td", {}, n.blurb), h("td", { class: "num" }, num(n.events)), h("td", { class: "acts" }, h("button", { onclick: () => show(n.id) }, "Open"), n.own && h("button", { class: "ghost square", "aria-label": `Delete ${n.name}`, "data-tip": "Delete", onclick: () => ask(n) }, icon("trash"))))))));
}
function ask(n) {
  const d = $("dialog"); fill(d, h("form", { method: "dialog", onsubmit: async (e) => { if (e.submitter?.value !== "yes") return; try { await del(`/api/networks/${encodeURIComponent(n.id)}`); toast(`${n.name} was deleted`); nets(); } catch (x) { toast(x.message, true); } } }, h("header", {}, h("h2", {}, `Delete ${n.name}?`)), h("p", {}, "TRAIL removes what it learned, your notes and the live logins of this network. Your original log file stays."), h("footer", {}, h("button", { value: "no" }, "Keep it"), h("button", { value: "yes", class: "danger" }, "Delete"))));
  d.showModal();
}
