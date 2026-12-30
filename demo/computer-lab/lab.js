"use strict";

const byId = (id) => document.getElementById(id);
const canvas = byId("network");
const ctx = canvas.getContext("2d");
const number = new Intl.NumberFormat();
const score = new Intl.NumberFormat("en", { minimumFractionDigits: 4, maximumFractionDigits: 8 });
const utcClock = new Intl.DateTimeFormat("en-GB", {
  hour: "2-digit", minute: "2-digit", second: "2-digit", timeZone: "UTC",
});
const recordedTime = (event) => new Date(event.event_time_us / 1000);
const clockLabel = (time) => `${utcClock.format(time)} UTC`;
const palette = getComputedStyle(document.documentElement);
const color = (name) => palette.getPropertyValue(name).trim();
let data;
let position = 0;
let selected = "";
let inspected = null;
let revealed = [];
let playing = false;
let lastClock = 0;

function draw() {
  if (!ctx || !data || !canvas.clientWidth) return;
  const width = canvas.clientWidth;
  const preferred = data.hosts.length <= 16 ? 4 : data.hosts.length <= 24 ? 6 : 8;
  const columns = Math.max(2, Math.min(preferred, Math.floor(width / 74)));
  const rowHeight = 72;
  const height = Math.ceil(data.hosts.length / columns) * rowHeight + 20;
  const spacing = (width - 20) / columns;
  const ratio = window.devicePixelRatio || 1;
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
    canvas.style.height = `${height}px`;
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.lineWidth = 1;
  const locations = new Map(data.hosts.map((host, i) => [
    host, [10 + (i % columns + .5) * spacing, 34 + Math.floor(i / columns) * rowHeight],
  ]));
  const latest = new Map();
  for (const event of revealed.slice(-20)) {
    latest.set(event.source_host + "|" + event.destination_host, event);
  }
  const edge = (event, highlighted) => {
    const origin = locations.get(event.source_host);
    const destination = locations.get(event.destination_host);
    if (!origin || !destination || origin === destination) return;
    const [x, y] = origin;
    const [destinationX, destinationY] = destination;
    const angle = Math.atan2(destinationY - y, destinationX - x);
    const cos = Math.cos(angle);
    const sin = Math.sin(angle);
    const dx = destinationX - 21 * cos;
    const dy = destinationY - 21 * sin;
    const edgeColor = color(event.is_alert ? "--warning" : highlighted ? "--accent" : "--graph-edge");
    ctx.globalAlpha = highlighted || event.is_alert ? 1 : inspected ? .22 : .44;
    ctx.strokeStyle = ctx.fillStyle = edgeColor;
    ctx.lineWidth = highlighted ? 2.5 : event.is_alert ? 2 : 1.2;
    ctx.beginPath();
    ctx.moveTo(x + 21 * cos, y + 21 * sin);
    ctx.lineTo(dx, dy);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(dx, dy);
    ctx.lineTo(dx - 7 * Math.cos(angle - .5), dy - 7 * Math.sin(angle - .5));
    ctx.lineTo(dx - 7 * Math.cos(angle + .5), dy - 7 * Math.sin(angle + .5));
    ctx.fill();
  };
  for (const event of latest.values()) {
    if (!inspected || inspected.event_id !== event.event_id) edge(event, false);
  }
  if (inspected) edge(inspected, true);
  ctx.globalAlpha = 1;
  ctx.font = "600 12px Segoe UI, sans-serif";
  ctx.textAlign = "center";
  for (const [host, [x, y]] of locations) {
    const active = host === selected || inspected?.source_host === host
      || inspected?.destination_host === host;
    const iconColor = color(active ? "--graph-node" : "--muted");
    ctx.strokeStyle = iconColor;
    ctx.fillStyle = color(active ? "--accent-soft" : "--panel");
    ctx.lineWidth = active ? 2.1 : 1.4;
    ctx.beginPath();
    ctx.roundRect(x - 17, y - 13, 34, 23, 4);
    ctx.fill();
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x - 17, y + 5);
    ctx.lineTo(x + 17, y + 5);
    ctx.moveTo(x, y + 10);
    ctx.lineTo(x, y + 15);
    ctx.moveTo(x - 8, y + 15);
    ctx.lineTo(x + 8, y + 15);
    ctx.stroke();
    ctx.fillStyle = iconColor;
    ctx.fillText(host, x, y + 32);
  }
}

function updatePlayback() {
  byId("pause").textContent = playing ? "Pause" : position === data.events.length ? "Replay" : "Resume";
}

function updateTimeline() {
  const seek = byId("timeline-seek");
  const clock = byId("timeline-time");
  const latest = data.events[position - 1];
  seek.value = String(position);
  const percent = data.events.length ? position * 100 / data.events.length : 0;
  seek.style.setProperty("--seek-progress", `${percent}%`);
  if (latest) {
    const time = recordedTime(latest);
    clock.dateTime = time.toISOString();
    clock.textContent = clockLabel(time);
  } else {
    clock.removeAttribute("datetime");
    clock.textContent = "Before first event";
  }
  seek.setAttribute("aria-valuetext", `${position} of ${data.events.length}, ${clock.textContent}`);
}

function updateInspector() {
  const detail = byId("event-details");
  const status = byId("inspector-status");
  detail.hidden = !inspected;
  const message = inspected ? `Recorded event #${inspected.processing_sequence} · ${clockLabel(recordedTime(inspected))}`
    : "Choose an event from the list to see the recorded decision.";
  if (status.textContent !== message) status.textContent = message;
  if (inspected) {
    byId("event-source").textContent = inspected.source_host;
    byId("event-destination").textContent = inspected.destination_host;
    byId("event-score").textContent = score.format(inspected.anomaly_score);
    byId("event-score").title = String(inspected.anomaly_score);
    const comparator = inspected.threshold_semantics === "strict" ? ">" : "≥";
    byId("event-threshold").textContent = `${comparator} ${score.format(inspected.threshold)}`;
    byId("event-threshold").title = `${comparator} ${inspected.threshold}`;
    byId("event-decision").textContent = inspected.is_alert ? "Alert" : "No alert";
    byId("event-decision").classList.toggle("flag", inspected.is_alert);
  }
  for (const button of byId("events").querySelectorAll("button[data-event-id]")) {
    const active = button.dataset.eventId === String(inspected?.event_id);
    button.setAttribute("aria-pressed", String(active));
    button.closest("tr").classList.toggle("event-selected", active);
  }
}

function inspect(event) {
  if (!event) return;
  inspected = event;
  playing = false;
  updatePlayback();
  updateInspector();
  draw();
}

function render() {
  revealed = data.events.slice(0, position).filter(event => !selected
    || event.source_host === selected || event.destination_host === selected);
  if (inspected && !revealed.includes(inspected)) inspected = null;
  byId("progress").textContent = `${position} of ${data.events.length} post-warm-up events`
    + (selected ? ` · ${revealed.length} involving ${selected}` : "");
  updateTimeline();
  updatePlayback();
  byId("all").disabled = !selected;
  byId("inspect-latest").disabled = !revealed.length;
  for (const button of byId("hosts").children) {
    button.setAttribute("aria-pressed", String(button.textContent === selected));
  }
  draw();
  const rows = revealed.slice(-30).reverse().map(event => {
    const row = document.createElement("tr");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "event-button";
    button.dataset.eventId = String(event.event_id);
    button.textContent = `#${event.processing_sequence}`;
    button.setAttribute("aria-label", `Inspect event #${event.processing_sequence}`);
    button.addEventListener("click", () => inspect(event));
    row.insertCell().append(button);
    const values = [
      event.source_host, event.destination_host, event.anomaly_score.toFixed(4),
      event.is_alert ? "Alert" : "No alert",
    ];
    for (const entry of values) {
      const cell = row.insertCell();
      cell.textContent = entry;
    }
    if (event.is_alert) row.lastChild.className = "flag";
    return row;
  });
  byId("events").replaceChildren(...rows);
  if (!rows.length) {
    const cell = byId("events").insertRow().insertCell();
    cell.colSpan = 5;
    cell.textContent = "No events shown for this selection yet.";
  }
  updateInspector();
}

function load(snapshot) {
  data = snapshot;
  const sorted = data.events.map(event => event.scoring_latency_ms).sort((a, b) => a - b);
  byId("status").textContent = "Replay ready";
  byId("host-count").textContent = number.format(data.hosts.length);
  byId("scored").textContent = number.format(data.scored);
  byId("alerts").textContent = number.format(data.events.filter(event => event.is_alert).length);
  byId("latency").textContent = sorted.length
    ? sorted[Math.ceil(sorted.length * .95) - 1].toFixed(2) + " ms" : "—";
  byId("model").textContent = `${data.model.toUpperCase()} · threshold ${data.threshold.toFixed(4)} · ${data.warm_up_count} warm-up events`;
  byId("hosts").replaceChildren(...data.hosts.map(host => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "host";
    button.textContent = host;
    button.addEventListener("click", () => { selected = host; render(); });
    return button;
  }));
  byId("all").addEventListener("click", () => { selected = ""; render(); });
  const seek = byId("timeline-seek");
  seek.max = String(data.events.length);
  seek.disabled = byId("restart").disabled = byId("pause").disabled = !data.events.length;
  seek.addEventListener("pointerdown", () => {
    playing = false;
    updatePlayback();
  });
  seek.addEventListener("input", () => {
    playing = false;
    position = Number(seek.value);
    render();
  });
  byId("inspect-latest").addEventListener("click", () => inspect(revealed.at(-1)));
  byId("events").addEventListener("focusin", (event) => {
    if (playing && event.target.matches("button[data-event-id]")) {
      playing = false;
      updatePlayback();
    }
  });
  byId("restart").addEventListener("click", () => { position = 0; playing = true; render(); });
  byId("pause").addEventListener("click", () => {
    if (position === data.events.length) position = 0;
    playing = !playing;
    render();
  });
  position = Math.min(16, data.events.length);
  playing = position < data.events.length;
  render();
  window.addEventListener("resize", draw);
  setInterval(() => {
    if (!playing) return;
    const now = performance.now();
    if (now - lastClock < 130) return;
    lastClock = now;
    position = Math.min(position + 1, data.events.length);
    if (position === data.events.length) playing = false;
    render();
  }, 150);
}

async function poll() {
  try {
    const response = await fetch("/api/demo", { cache: "no-store" });
    if (!response.ok) throw new Error("The local server did not return the replay.");
    const snapshot = await response.json();
    if (snapshot.status === "ready") load(snapshot);
    else if (snapshot.status === "error") throw new Error("Replay failed. Check the launcher window.");
    else setTimeout(poll, 500);
  } catch (error) {
    byId("status").textContent = error.message;
  }
}

void poll();
