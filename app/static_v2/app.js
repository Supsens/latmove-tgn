/* latmove-tgn v2 console — WebSocket live client. No frameworks, no build step. */
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const el = {
    liveDot: $("liveDot"), liveText: $("liveText"),
    epsSlider: $("epsSlider"), epsVal: $("epsVal"),
    btnPlay: $("btnPlay"), btnPause: $("btnPause"), btnDrill: $("btnDrill"), btnReset: $("btnReset"),
    stProcessed: $("stProcessed"), stTotal: $("stTotal"), stEps: $("stEps"),
    stRed: $("stRed"), stRedFlag: $("stRedFlag"), stBenFlag: $("stBenFlag"),
    stAlerts: $("stAlerts"), stThr: $("stThr"), stDrill: $("stDrill"),
    spark: $("spark"), evBody: $("evBody"),
    pathTitle: $("pathTitle"), pathEmpty: $("pathEmpty"), pathSvg: $("pathSvg"),
    alertStrip: $("alertStrip"), alertChain: $("alertChain"), alertExplain: $("alertExplain"),
    alertBox: $("alertBox"), histList: $("histList"), metaBox: $("metaBox"),
    ftrClock: $("ftrClock"),
  };

  const state = {
    ws: null,
    threshold: 0.5,
    series: [],          // {risk, hot, label}
    rowsShown: 0,
    epsWindow: [],       // [wallMs, count]
    lastAlertWall: 0,
  };

  // ---------------------------------------------------------------- utils
  const fmt = (n) => n.toLocaleString("en-US");
  const post = (path) => fetch(path, { method: "POST" }).catch(() => {});

  function setLive(mode, text) {
    el.liveDot.className = "live-dot" + (mode === "on" ? " on" : mode === "err" ? " err" : "");
    el.liveText.textContent = text;
  }

  // ---------------------------------------------------------------- stats
  function renderStats(s) {
    if (!s) return;
    el.stProcessed.textContent = fmt(s.processed);
    el.stTotal.textContent = "of " + fmt(s.total) + " test events";
    el.stRed.textContent = fmt(s.redteam_seen);
    el.stRedFlag.textContent = fmt(s.redteam_flagged);
    el.stBenFlag.textContent = fmt(s.benign_flagged);
    el.stAlerts.textContent = fmt(s.alerts);
    // injected drill events are tracked separately and never counted as detections
    el.stDrill.textContent = fmt(s.drill_flagged || 0) + "/" + fmt(s.drill_events || 0);
    el.stThr.textContent = s.threshold.toFixed(3);
    state.threshold = s.threshold;
  }

  function noteThroughput(count) {
    const now = performance.now();
    state.epsWindow.push([now, count]);
    while (state.epsWindow.length && now - state.epsWindow[0][0] > 5000) state.epsWindow.shift();
    const total = state.epsWindow.reduce((a, x) => a + x[1], 0);
    const spanS = state.epsWindow.length > 1
      ? (now - state.epsWindow[0][0]) / 1000 : 1;
    el.stEps.textContent = (total / Math.max(spanS, 0.25)).toFixed(1);
  }

  // ---------------------------------------------------------------- spark
  function renderSpark() {
    const c = el.spark;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth, h = c.clientHeight || 34;
    if (!w) return;
    c.width = w * dpr; c.height = h * dpr;
    const ctx = c.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, w, h);
    const pts = state.series.slice(-240);
    if (!pts.length) return;
    // threshold line
    const ty = h - state.threshold * (h - 4) - 2;
    ctx.strokeStyle = "rgba(196,92,38,0.35)";
    ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(0, ty); ctx.lineTo(w, ty); ctx.stroke();
    ctx.setLineDash([]);
    const dx = w / 240;
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      const x = w - (pts.length - i) * dx;
      const bh = Math.max(1.5, p.risk * (h - 4));
      ctx.fillStyle = p.hot ? "#c45c26" : p.label === 1 ? "#b08968" : "rgba(175,174,172,0.5)";
      ctx.fillRect(x, h - bh - 2, Math.max(dx - 0.6, 0.8), bh);
    }
  }

  // ---------------------------------------------------------------- events
  function renderRows(rows) {
    if (!rows || !rows.length) return;
    const frag = document.createDocumentFragment();
    for (let i = rows.length - 1; i >= 0; i--) {
      const e = rows[i];
      const tr = document.createElement("tr");
      const hot = e.risk >= state.threshold;
      tr.className =
        (hot ? "hot " : "") + (e.injected ? "drill " : "") + (e.label === 1 && !e.injected ? "red " : "") + "new";
      tr.innerHTML =
        `<td class="t">${e.t}</td>` +
        `<td class="etype">${e.etype}</td>` +
        `<td>${e.src}</td><td>${e.dst}</td>` +
        `<td class="num risk">${e.risk.toFixed(3)}</td>`;
      frag.appendChild(tr);
      state.series.push({ risk: e.risk, hot, label: e.label });
    }
    if (state.series.length > 600) state.series = state.series.slice(-600);
    el.evBody.prepend(frag);
    while (el.evBody.children.length > 260) el.evBody.lastChild.remove();
    noteThroughput(rows.length);
    renderSpark();
  }

  // ---------------------------------------------------------------- path svg
  function renderPath(alert) {
    if (!alert || !alert.hops || alert.hops.length < 1) return;
    const hops = alert.hops.slice(0, 8);
    const nodes = [hops[0].src, ...hops.map((x) => x.dst)];
    const W = Math.max(560, nodes.length * 130);
    const H = 190, pad = 52, y = 92;
    const step = (W - pad * 2) / Math.max(nodes.length - 1, 1);
    const svg = el.pathSvg;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const col = (r) => (r >= state.threshold ? "#c45c26" : r >= 0.35 ? "#b08968" : "#6f8f6a");
    let inner = "";
    hops.forEach((hop, i) => {
      const x1 = pad + i * step, x2 = pad + (i + 1) * step;
      const c = col(hop.risk), hotW = hop.risk >= state.threshold ? 2.5 : 1.25;
      inner += `<line x1="${x1 + 22}" y1="${y}" x2="${x2 - 24}" y2="${y}" stroke="${c}" stroke-width="${hotW}"/>`;
      inner += `<polygon points="${x2 - 22},${y} ${x2 - 31},${y - 4.5} ${x2 - 31},${y + 4.5}" fill="${c}"/>`;
      inner += `<text x="${(x1 + x2) / 2}" y="${y - 14}" text-anchor="middle" fill="#afaeac" font-family="Geist Mono" font-size="11">hop ${i + 1} · ${hop.risk.toFixed(2)}</text>`;
      inner += `<text x="${(x1 + x2) / 2}" y="${y + 48}" text-anchor="middle" fill="#868584" font-family="Geist Mono" font-size="10">t=${hop.t}</text>`;
    });
    nodes.forEach((host, i) => {
      const x = pad + i * step;
      const end = i === 0 || i === nodes.length - 1;
      inner += `<circle cx="${x}" cy="${y}" r="${end ? 17 : 13}" fill="#1c1c1b" stroke="#c45c26" stroke-width="${end ? 2 : 1.25}"/>`;
      inner += `<text x="${x}" y="${y + 4}" text-anchor="middle" fill="#faf9f6" font-family="Geist Mono" font-size="10">${i + 1}</text>`;
      inner += `<text x="${x}" y="${y + 34}" text-anchor="middle" fill="#faf9f6" font-family="Geist Mono" font-size="12">${host}</text>`;
      if (i === 0) inner += `<text x="${x}" y="${y - 32}" text-anchor="middle" fill="#868584" font-family="Geist" font-size="10">foothold</text>`;
      if (i === nodes.length - 1) inner += `<text x="${x}" y="${y - 32}" text-anchor="middle" fill="#c45c26" font-family="Geist" font-size="10">current</text>`;
    });
    svg.innerHTML = inner;
    svg.classList.remove("hidden");
    el.pathEmpty.classList.add("hidden");
    el.pathTitle.textContent =
      "Reconstructed path · " + (alert.drill ? "red-team drill (injected)" : "live LANL traffic");
  }

  function renderAlert(alert) {
    if (!alert) return;
    if (alert.wall && alert.wall === state.lastAlertWall) return;
    state.lastAlertWall = alert.wall || 0;
    renderPath(alert);
    el.alertStrip.classList.remove("hidden");
    el.alertChain.textContent = alert.path.join(" → ");
    el.alertExplain.textContent = alert.explanation;

    let html = "";
    if (alert.drill) html += `<span class="drill-tag">INJECTED DRILL — excluded from metrics</span>`;
    html += `<p class="chain">${alert.path.join(" → ")}</p>`;
    html += `<p class="meta-line">${alert.kind === "path" ? alert.hops.length + " hop chain" : "single edge"} · delay ${alert.delay ?? "—"}s · threshold ${alert.threshold.toFixed(2)}</p>`;
    html += `<table><thead><tr><th>#</th><th>src</th><th>dst</th><th>risk</th></tr></thead><tbody>`;
    alert.hops.slice(0, 8).forEach((h, i) => {
      html += `<tr><td>${i + 1}</td><td>${h.src}</td><td>${h.dst}</td><td>${h.risk.toFixed(2)}</td></tr>`;
    });
    html += `</tbody></table>`;
    el.alertBox.innerHTML = html;
  }

  function renderHistory(hist) {
    if (!hist) return;
    el.histList.innerHTML = hist
      .map((h) => {
        const d = new Date(h.wall * 1000);
        const hh = d.toTimeString().slice(0, 8);
        return `<li><span class="hp">${hh}</span><span class="hc">${h.path.join("→")}</span>` +
          (h.drill ? `<span class="drill-mini">drill</span>` : "") +
          `<span class="hr">${h.peak.toFixed(2)}</span></li>`;
      })
      .join("");
  }

  // ---------------------------------------------------------------- meta
  async function loadMeta() {
    try {
      const m = await (await fetch("/api/v2/meta")).json();
      state.threshold = m.threshold;
      const s = m.slice || {};
      el.metaBox.innerHTML =
        `<div>hosts <b>${fmt(m.n_nodes)}</b></div>` +
        `<div>events in slice <b>${fmt(m.n_events)}</b></div>` +
        `<div>test events <b>${fmt(m.n_test)}</b></div>` +
        `<div>red-team labels <b>${fmt(s.n_malicious || 0)}</b></div>` +
        `<div>checkpoint <b>${m.checkpoint || "none"}</b></div>` +
        `<div>threshold <b>${m.threshold.toFixed(3)}</b></div>` +
        `<div style="margin-top:6px;color:#868584">model: compact TGN — GRU memory,<br>time encoding, dual heads (~66k params)</div>`;
    } catch { /* backend warming up */ }
  }

  // ---------------------------------------------------------------- websocket
  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    state.ws = ws;
    setLive("", "connecting");
    ws.onopen = () => setLive("on", "live");
    ws.onclose = () => { setLive("err", "reconnecting"); setTimeout(connect, 1500); };
    ws.onerror = () => ws.close();
    ws.onmessage = (msg) => {
      let d; try { d = JSON.parse(msg.data); } catch { return; }
      if (d.type === "hello") {
        renderStats(d.stats); renderAlert(d.alert); renderHistory(d.history);
        if (d.recent) renderRows(d.recent);
        if (d.replay && d.replay.eps) {
          el.epsSlider.value = d.replay.eps;
          el.epsVal.textContent = `${Math.round(d.replay.eps)} ev/s`;
        }
      } else if (d.type === "events") {
        renderRows(d.events); renderStats(d.stats);
        renderAlert(d.alert); renderHistory(d.history);
      } else if (d.type === "reset") {
        el.evBody.innerHTML = ""; state.series = []; state.lastAlertWall = 0;
        renderStats(d.stats); renderSpark();
        el.pathSvg.classList.add("hidden"); el.pathEmpty.classList.remove("hidden");
        el.alertStrip.classList.add("hidden");
        el.alertBox.innerHTML = `<p class="dim-p">No alert yet.</p>`;
        el.histList.innerHTML = "";
        el.pathTitle.textContent = "Reconstructed path";
      } else if (d.type === "done") {
        setLive("on", "replay finished");
        renderStats(d.stats);
      }
    };
  }

  // ---------------------------------------------------------------- controls
  el.btnPlay.addEventListener("click", () => post(`/api/v2/start?eps=${el.epsSlider.value}`));
  el.btnPause.addEventListener("click", () => post("/api/v2/pause"));
  el.btnReset.addEventListener("click", () => post("/api/v2/reset"));
  el.btnDrill.addEventListener("click", () => post("/api/v2/drill"));
  el.epsSlider.addEventListener("input", () => {
    el.epsVal.textContent = `${el.epsSlider.value} ev/s`;
  });
  el.epsSlider.addEventListener("change", () => post(`/api/v2/speed?eps=${el.epsSlider.value}`));

  setInterval(() => {
    el.ftrClock.textContent = new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";
  }, 1000);
  window.addEventListener("resize", renderSpark);

  loadMeta();
  connect();
})();
