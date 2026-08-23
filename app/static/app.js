const logBody = document.getElementById("log-body");
const hopBody = document.getElementById("hop-body");
const alertEmpty = document.getElementById("alert-empty");
const alertBody = document.getElementById("alert-body");
const alertPath = document.getElementById("alert-path");
const alertDelay = document.getElementById("alert-delay");
const alertExpl = document.getElementById("alert-expl");
const metaEl = document.getElementById("meta");

let playing = false;
let timer = null;
let cy = null;

function fmt(n) {
  return Number(n).toFixed(2);
}

function renderAlert(alert) {
  if (!alert || !alert.path || alert.path.length === 0) {
    alertEmpty.hidden = false;
    alertBody.hidden = true;
    return;
  }
  alertEmpty.hidden = true;
  alertBody.hidden = false;
  alertPath.textContent = alert.path.join(" → ");
  alertDelay.textContent = alert.delay == null ? "" : `Delay ${alert.delay}s · threshold ${fmt(alert.threshold)}`;
  alertExpl.textContent = alert.explanation || "";
  hopBody.innerHTML = "";
  for (const h of alert.hops || []) {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${h.src}</td><td>${h.dst}</td><td>${fmt(h.risk)}</td>`;
    hopBody.appendChild(tr);
  }
}

function renderLog(events) {
  for (const e of events) {
    const tr = document.createElement("tr");
    if (e.risk >= 0.55) tr.classList.add("hot");
    if (e.injected) tr.classList.add("inj");
    tr.innerHTML = `<td>${e.t}</td><td>${e.src}</td><td>${e.dst}</td><td>${fmt(e.risk)}</td>`;
    logBody.prepend(tr);
  }
  while (logBody.rows.length > 400) logBody.deleteRow(-1);
}

function renderGraph(graph) {
  if (!cy) {
    cy = cytoscape({
      container: document.getElementById("cy"),
      style: [
        { selector: "node", style: { "background-color": "#6b6e74", label: "data(id)", color: "#c8c8c8", "font-size": 8, "font-family": "IBM Plex Mono", "text-valign": "bottom", "text-margin-y": 4, width: 8, height: 8 } },
        { selector: "edge", style: { width: 0.8, "line-color": "#3a3b40", "curve-style": "bezier", "target-arrow-shape": "triangle", "target-arrow-color": "#3a3b40", "arrow-scale": 0.6 } },
        { selector: ".pathn", style: { "background-color": "#c45c26", width: 12, height: 12 } },
        { selector: ".pathe", style: { "line-color": "#c45c26", "target-arrow-color": "#c45c26", width: 2 } },
      ],
      layout: { name: "cose", animate: false, padding: 12 },
    });
  }
  const pathSet = new Set(graph.path || []);
  const pathEdges = new Set();
  for (let i = 0; i + 1 < (graph.path || []).length; i++) {
    pathEdges.add(graph.path[i] + "->" + graph.path[i + 1]);
  }
  const seenN = new Set();
  const els = [];
  for (const n of graph.nodes || []) {
    if (seenN.has(n)) continue;
    seenN.add(n);
    els.push({ data: { id: n }, classes: pathSet.has(n) ? "pathn" : "" });
  }
  const seenE = new Set();
  for (const e of graph.edges || []) {
    const id = e.src + "->" + e.dst;
    if (seenE.has(id) || e.src === e.dst) continue;
    seenE.add(id);
    els.push({ data: { id, source: e.src, target: e.dst }, classes: pathEdges.has(id) ? "pathe" : "" });
  }
  cy.elements().remove();
  cy.add(els);
  cy.layout({ name: "cose", animate: false, padding: 16 }).run();
}

async function step() {
  const res = await fetch("/api/step?n=24", { method: "POST" });
  const data = await res.json();
  renderLog(data.events || []);
  renderAlert(data.alert);
  if (data.graph) renderGraph(data.graph);
}

async function loadMeta() {
  const res = await fetch("/api/meta");
  const data = await res.json();
  metaEl.textContent = JSON.stringify(
    {
      nodes: data.n_nodes,
      events: data.n_events,
      threshold: data.threshold,
      checkpoint: data.has_checkpoint,
      slice: data.slice,
    },
    null,
    2
  );
}

document.getElementById("btn-replay").onclick = () => {
  if (timer) return;
  playing = true;
  timer = setInterval(() => {
    if (!playing) return;
    step().catch(console.error);
  }, 700);
  step();
};
document.getElementById("btn-pause").onclick = () => {
  playing = false;
  if (timer) clearInterval(timer);
  timer = null;
};
document.getElementById("btn-reset").onclick = async () => {
  playing = false;
  if (timer) clearInterval(timer);
  timer = null;
  await fetch("/api/reset", { method: "POST" });
  logBody.innerHTML = "";
  renderAlert(null);
  if (cy) cy.elements().remove();
};
document.getElementById("btn-attack").onclick = async () => {
  await fetch("/api/attack", { method: "POST" });
  for (let i = 0; i < 8; i++) await step();
};

loadMeta();
