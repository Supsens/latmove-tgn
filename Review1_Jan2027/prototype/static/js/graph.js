// The host map. Hosts sit in fixed slots so nothing jitters; a selected case is laid out as a numbered trail.
import { clamp, mid } from "./util.js";

const CAP = 120, QUIET_CAP = 66, NEW_PER_TICK = 4, QUIET_EDGES = 9, ODD_EDGES = 15, FOCUS_HOSTS = 16;
const QUIET_MS = 12000, EDGE_MS = 2600, ODD_EDGE_MS = 16000, MOVE_MS = 650, STEP_MS = 300;
const ease = (x) => (x < 0.5 ? 4 * x ** 3 : 1 - (-2 * x + 2) ** 3 / 2);
const calm = matchMedia("(prefers-reduced-motion: reduce)");

/** Evenly spread slots: a seeded scatter relaxed a few times (Lloyd), so it looks natural and never changes. */
function makeSlots(n) {
  let seed = 11;
  const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const A = 2.1, pts = Array.from({ length: n }, () => [rnd() * A, rnd()]);
  const probe = Array.from({ length: 5200 }, (_, i) => [((i * 0.754877666) % 1) * A, (i * 0.569840291) % 1]);
  for (let it = 0; it < 26; it++) {
    const sum = pts.map(() => [0, 0, 0]);
    for (const [x, y] of probe) {
      let b = 0, bd = 9;
      for (let k = 0; k < n; k++) { const d = (pts[k][0] - x) ** 2 + (pts[k][1] - y) ** 2; if (d < bd) { bd = d; b = k; } }
      sum[b][0] += x; sum[b][1] += y; sum[b][2]++;
    }
    sum.forEach(([x, y, c], k) => { if (c) pts[k] = [x / c, y / c]; });
  }
  return pts.map(([x, y]) => ({ x: x / A, y }));
}

/** [1,2,3,6] -> "1–3, 6" */
function runs(a) {
  const out = [];
  for (let i = 0; i < a.length; i++) { let j = i; while (a[j + 1] === a[j] + 1) j++; out.push(j > i + 1 ? `${a[i]}–${a[j]}` : a.slice(i, j + 1).join(", ")); i = j; }
  return out.join(", ");
}

export class HostGraph {
  constructor(canvas, { hover, pick }) {
    this.cv = canvas; this.cx = canvas.getContext("2d");
    this.onHover = hover; this.onPick = pick;
    this.slots = makeSlots(CAP);
    this.threshold = 1000; this.playing = false; this.truth = false; this.top = 0;
    this.caseHosts = new Map(); this.caseLinks = [];
    this.reset(); this.theme();
    new ResizeObserver(() => this.resize()).observe(canvas.parentElement);
    this.resize();
    canvas.addEventListener("pointermove", (e) => this.point(e));
    canvas.addEventListener("pointerleave", () => this.setHover(null));
    canvas.addEventListener("click", (e) => { this.point(e); if (this.hot?.id) this.onPick(this.hot.id); });
  }

  reset() {
    this.nodes = new Map(); this.edges = []; this.used = new Set();
    this.age = 0; this.last = performance.now(); this.focus = null; this.hot = null; this.hotStep = -1;
    this.wake(1000);
  }
  resize() {
    const r = this.cv.parentElement.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2.5);
    if (!r.width || !r.height) return;
    this.w = r.width; this.h = r.height;
    this.cv.width = Math.round(r.width * d); this.cv.height = Math.round(r.height * d);
    this.cx.setTransform(d, 0, 0, d, 0, 0);
    this.rem = parseFloat(getComputedStyle(document.documentElement).fontSize) / 15;
    this.draw(performance.now());
  }
  theme() {
    const css = getComputedStyle(document.documentElement), v = (k) => css.getPropertyValue(k).trim();
    this.c = { bg: v("--panel"), ink: v("--ink"), ink2: v("--ink2"), quiet: v("--quiet"), edge: v("--edge"), accent: v("--accent"), alarm: v("--alarm"), onAlarm: v("--on-alarm"), good: v("--good") };
    this.wake();
  }
  setPlaying(on) { this.playing = on; this.wake(400); }
  setTruth(on) { this.truth = on; this.wake(200); }
  setInset(px) { if (px !== this.top) { this.top = px; this.wake(200); } }
  /** map: host -> case id. links: [from, to] pairs of the open cases, strongest case first. */
  setCases(map, links) {
    this.caseHosts = map; this.caseLinks = links;
    let room = 60;
    for (const [a, b] of links) for (const [x, y] of [[a, b], [b, a]]) if (this.nodes.has(x) || room-- > 0) { const n = this.admit(x, y, true); if (n) n.seen = this.age; }
    this.wake(600);
  }

  level(ev) { return ev > 1 ? clamp(Math.log10(ev) / Math.log10(Math.max(this.threshold, 10)), 0, 1) : 0; }
  loud(n) { return this.caseHosts.has(n.id) || this.level(n.ev) > 0.28; }

  // ---------- data in ----------
  ingest(events, hosts) {
    // `hosts` is a snapshot of the hosts holding evidence; anyone missing from it holds (almost) none.
    for (const n of this.nodes.values()) n.ev = hosts?.[n.id] ?? 0;
    for (const [id, ev] of Object.entries(hosts || {})) if (this.level(ev) > 0.28 && !this.nodes.has(id)) { const n = this.admit(id, null, true); if (n) n.ev = ev; }
    let fresh = 0, calmEdges = 0;
    for (const e of events || []) {
      const odd = e.e > 8 || this.level(e.evidence) > 0.35;
      const miss = !this.nodes.has(e.src) + !this.nodes.has(e.dst);
      if (miss && !odd) {
        if (fresh >= NEW_PER_TICK || this.nodes.size + miss > QUIET_CAP) continue;
        fresh += miss;
      }
      const a = this.admit(e.src, e.dst, odd), b = this.admit(e.dst, e.src, odd);
      if (!a || !b) continue;
      for (const [n, id] of [[a, e.src], [b, e.dst]]) {
        n.seen = this.age;
        n.ev = hosts?.[id] ?? n.ev;
        if (e.truth === true) n.truth = true;
      }
      if (!odd && ++calmEdges > (this.few ? 40 : QUIET_EDGES)) continue;
      this.edges.push({ a: e.src, b: e.dst, born: this.age, odd, strong: this.level(e.evidence), ok: e.ok !== false, truth: e.truth === true });
    }
    const odd = this.edges.filter((e) => e.odd);
    if (odd.length > ODD_EDGES) {
      // At high speed keep only the strongest and newest, so the map stays readable.
      const score = (e) => e.strong - (this.age - e.born) / ODD_EDGE_MS, out = new Set(odd.sort((a, b) => score(b) - score(a)).slice(ODD_EDGES));
      this.edges = this.edges.filter((e) => !out.has(e));
    }
    this.wake(300);
  }
  admit(id, partner, force) {
    const old = this.nodes.get(id);
    if (old) { old.gone = 0; return old; }
    if (this.nodes.size >= CAP) {
      if (!force) return null;
      let worst = null;
      for (const n of this.nodes.values()) {
        if (n.id === partner || this.caseHosts.has(n.id)) continue;
        if (!worst || this.level(n.ev) * 1e6 + n.seen < this.level(worst.ev) * 1e6 + worst.seen) worst = n;
      }
      if (!worst) return null;
      this.drop(worst);
    }
    if (this.few) return this.place(id, this.spread());
    const p = this.nodes.get(partner), at = p ? this.slots[p.slot] : { x: 0.5, y: 0.5 };
    let best = -1, bd = 1e9, salt = 0;
    for (const ch of id) salt = (salt * 31 + ch.charCodeAt(0)) % 9973;
    for (let k = 0; k < CAP; k++) {
      if (this.used.has(k)) continue;
      // Near its partner, but not piled on top of it; unconnected hosts scatter.
      const q = this.slots[k], d = p ? Math.abs(Math.hypot((q.x - at.x) * 2.1, q.y - at.y) - 0.17) : ((k * 7919 + salt) % 997) / 997;
      if (d < bd) { bd = d; best = k; }
    }
    return best < 0 ? null : this.place(id, best);
  }
  /** Small networks: every new machine takes the free place farthest from the others. */
  spread() {
    let best = 0, bd = -1;
    for (let k = 0; k < CAP; k++) {
      if (this.used.has(k)) continue;
      const q = this.slots[k]; let d = Math.min(q.x * 2.1, (1 - q.x) * 2.1, q.y, 1 - q.y) * 2.2;
      for (const u of this.used) d = Math.min(d, Math.hypot((this.slots[u].x - q.x) * 2.1, this.slots[u].y - q.y));
      if (d > bd) { bd = d; best = k; }
    }
    return best;
  }
  place(id, best) {
    this.used.add(best);
    const n = { id, slot: best, ev: 0, seen: this.age, alpha: 0, gone: 0, truth: false, r: 4 };
    this.nodes.set(id, n);
    return n;
  }
  drop(n) { this.nodes.delete(n.id); this.used.delete(n.slot); this.edges = this.edges.filter((e) => e.a !== n.id && e.b !== n.id); }

  // ---------- selected case ----------
  setFocus(c, replay = true) {
    if (!c) { if (this.focus && !this.focus.leaving) this.focus.leaving = performance.now(); this.wake(MOVE_MS + 200); return; }
    const same = this.focus && this.focus.id === c.id && !this.focus.leaving, now = performance.now();
    const all = (c.path || []).map((st, i) => ({ ...st, i }));
    // A very large case would be unreadable, so the map keeps its strongest steps; the list below shows every step.
    const keep = new Set(), on = new Set();
    for (const st of [...all].sort((a, b) => (b.e || 0) - (a.e || 0))) {
      const more = (on.has(st.src) ? 0 : 1) + (st.dst !== st.src && !on.has(st.dst) ? 1 : 0);
      if (on.size + more <= FOCUS_HOSTS) { on.add(st.src); on.add(st.dst); keep.add(st.i); }
    }
    const steps = all.filter((st) => keep.has(st.i)), ids = [], depth = new Map(), links = new Map(), jumps = [], truth = new Set();
    steps.forEach((st, n) => {
      const prev = steps[n - 1];
      if (!depth.has(st.src)) {
        // Starts somewhere new: tied to the step before by the account, not by a login. Drawn as a dotted line.
        depth.set(st.src, prev ? (prev.cred === st.cred ? depth.get(prev.dst) + 1 : 0) : 0); ids.push(st.src);
        if (prev) jumps.push({ a: prev.dst, b: st.src, n, same: prev.cred === st.cred });
      }
      if (!depth.has(st.dst)) { depth.set(st.dst, depth.get(st.src) + 1); ids.push(st.dst); }
      const k = JSON.stringify([st.src, st.dst]);
      if (!links.has(k)) links.set(k, { a: st.src, b: st.dst, first: n, nums: [], truth: false, refused: true });
      const l = links.get(k); l.nums.push(st.i + 1); l.truth ||= st.truth === true; l.refused &&= st.refused === true;
      if (st.truth === true) { truth.add(st.src); truth.add(st.dst); }
    });
    const cols = [];
    for (const id of ids) (cols[depth.get(id)] ||= []).push(id);
    this.focus = { id: c.id, ids, links: [...links.values()], jumps, truth, cols: cols.filter(Boolean), verdict: c.verdict, hidden: all.length - steps.length,
      pace: Math.min(STEP_MS, 3600 / Math.max(links.size, 1)), at: same && !replay ? this.focus.at : now, mixFrom: this.focus ? this.mix || 0 : 0, leaving: 0 };
    this.wake(MOVE_MS + 5000);
  }
  /** Small networks stay on screen and are spread out. */
  setFew(on) { this.few = on; }
  highlightStep(i) { this.hotStep = i; this.wake(100); }
  /** Places for the selected case: a wave for a plain chain, otherwise columns from left (start) to right. */
  places() {
    const f = this.focus, R = this.rem, px = 74 * R, top = this.top + 34 * R, bot = this.h - 70 * R, room = Math.max(bot - top, 60), W = this.w - 2 * px, out = new Map();
    const fit = Math.max(2, Math.floor(room / (46 * R)) + 1), chain = f.cols.every((c) => c.length === 1);
    if (chain && f.cols.length > 9) {
      const per = clamp(Math.floor(W / (118 * R)), 3, 9), rows = Math.ceil(f.ids.length / per);
      f.ids.forEach((id, i) => { const row = Math.floor(i / per), c = row % 2 ? per - 1 - (i % per) : i % per; out.set(id, { x: px + (W * c) / (per - 1), y: top + (room * (row + 0.5)) / rows + Math.min(room / (rows * 5), 30 * R) * (c % 2 ? 1 : -1) }); });
      return out;
    }
    const cols = f.cols.flatMap((c) => { const n = Math.ceil(c.length / fit), size = Math.ceil(c.length / n); return Array.from({ length: n }, (_, i) => c.slice(i * size, (i + 1) * size)); });
    const wave = Math.min(room / 4, 46 * R);
    cols.forEach((c, i) => c.forEach((id, k) => {
      const x = px + (cols.length === 1 ? W / 2 : (W * i) / (cols.length - 1));
      // Neighbouring columns are shifted a little, so lines to the far column pass between the hosts of the near one.
      const gap = c.length > 1 ? Math.min(room / (c.length - 0.6), 92 * R) : 0;
      out.set(id, { x, y: (top + bot) / 2 + (chain ? wave * (i % 2 ? 1 : -1) : (k - (c.length - 1) / 2 + (i % 2 ? -0.125 : 0.25)) * gap) });
    }));
    return out;
  }

  // ---------- drawing ----------
  wake(ms = 50) { this.until = Math.max(this.until || 0, performance.now() + ms); if (!this.raf) this.raf = requestAnimationFrame((t) => this.frame(t)); }
  frame() {
    this.raf = 0;
    const now = performance.now(), dt = Math.min(now - this.last, 100);
    this.last = now;
    if (this.playing) this.age += dt;
    for (const n of [...this.nodes.values()]) {
      if (!n.gone && !this.few && !this.loud(n) && this.age - n.seen > QUIET_MS) n.gone = 1;
      n.alpha = clamp(n.alpha + (n.gone ? -dt : dt) / 450, 0, 1);
      if (n.gone && n.alpha === 0) this.drop(n);
    }
    this.edges = this.edges.filter((e) => this.age - e.born < (e.odd ? ODD_EDGE_MS : EDGE_MS));
    this.draw(now);
    if (this.playing || now < this.until) this.raf = requestAnimationFrame((t) => this.frame(t));
  }
  slotXY(n) {
    const p = 30 * this.rem, q = this.slots[n.slot], top = this.top + p;
    return { x: p + q.x * (this.w - 2 * p), y: top + q.y * (this.h - top - p * 1.5) };
  }
  curve(a, b, bend) {
    const dx = b.x - a.x, dy = b.y - a.y, L = Math.hypot(dx, dy) || 1;
    return { x: (a.x + b.x) / 2 - (dy / L) * bend, y: (a.y + b.y) / 2 + (dx / L) * bend };
  }
  arrow(a, b, c, rb, size) {
    const g = this.cx, ang = Math.atan2(b.y - c.y, b.x - c.x), x = b.x - Math.cos(ang) * rb, y = b.y - Math.sin(ang) * rb;
    g.beginPath(); g.moveTo(x, y);
    g.lineTo(x - size * Math.cos(ang - 0.42), y - size * Math.sin(ang - 0.42));
    g.lineTo(x - size * Math.cos(ang + 0.42), y - size * Math.sin(ang + 0.42));
    g.closePath(); g.fill();
  }
  diamond(x, y, r) { const g = this.cx; g.beginPath(); g.moveTo(x, y - r); g.lineTo(x + r, y); g.lineTo(x, y + r); g.lineTo(x - r, y); g.closePath(); }
  text(str, x, y, px, weight, color) {
    const g = this.cx;
    g.font = `${weight} ${px}px system-ui, "Segoe UI", sans-serif`; g.textAlign = "center"; g.textBaseline = "middle";
    g.lineWidth = 4; g.strokeStyle = this.c.bg; g.lineJoin = "round"; g.strokeText(str, x, y);
    g.fillStyle = color; g.fillText(str, x, y);
  }

  draw(now) {
    if (!this.w) return;
    const g = this.cx, c = this.c, R = this.rem, f = this.focus;
    g.clearRect(0, 0, this.w, this.h);
    if (f) {
      if (f.leaving) this.mix = 1 - clamp((now - f.leaving) / MOVE_MS, 0, 1);
      else this.mix = Math.max(f.mixFrom, clamp((now - f.at) / MOVE_MS, 0, 1));
      if (calm.matches) this.mix = f.leaving ? 0 : 1;
      if (f.leaving && this.mix === 0) this.focus = null;
    } else this.mix = 0;
    const mix = ease(this.mix), dim = 1 - 0.86 * mix, inPath = new Set(this.focus?.ids), pos = new Map();
    for (const n of this.nodes.values()) pos.set(n.id, this.slotXY(n));

    g.lineCap = "round";
    // recent logins
    for (const e of this.edges) {
      const a = pos.get(e.a), b = pos.get(e.b);
      if (!a || !b || e.a === e.b) continue;
      const life = e.odd ? ODD_EDGE_MS : EDGE_MS, k = (this.age - e.born) / life;
      const near = this.hot && (e.a === this.hot.id || e.b === this.hot.id);
      const al = (1 - k) * (e.odd ? 0.95 : 0.5) * dim * Math.min(this.nodes.get(e.a).alpha, this.nodes.get(e.b).alpha);
      if (al < 0.01) continue;
      const q = this.curve(a, b, Math.min(Math.hypot(b.x - a.x, b.y - a.y) * 0.12, 22));
      g.globalAlpha = near ? Math.max(al, 0.9 * dim) : al;
      g.strokeStyle = g.fillStyle = e.odd ? c.accent : near ? c.ink2 : c.edge;
      g.lineWidth = (e.odd ? 1.8 + 1.6 * e.strong : 1.2) * R;
      g.setLineDash(e.ok ? [] : [5, 5]);
      g.beginPath(); g.moveTo(a.x, a.y); g.quadraticCurveTo(q.x, q.y, b.x, b.y); g.stroke();
      g.setLineDash([]);
      this.arrow(a, b, q, this.nodes.get(e.b).r + 2, (e.odd ? 9 : 6.5) * R);
      const u = (this.age - e.born) / 700;
      if (u < 1 && !calm.matches) {
        const v = 1 - u, x = v * v * a.x + 2 * v * u * q.x + u * u * b.x, y = v * v * a.y + 2 * v * u * q.y + u * u * b.y;
        g.beginPath(); g.arc(x, y, (e.odd ? 4 : 2.4) * R, 0, 7); g.fill();
      }
      if (this.truth && e.truth) { g.fillStyle = c.ink; this.diamond((a.x + b.x) / 4 + q.x / 2, (a.y + b.y) / 4 + q.y / 2, 6 * R); g.fill(); }
    }

    // trails of open cases, thin
    g.strokeStyle = g.fillStyle = c.alarm; g.lineWidth = 2 * R;
    for (const [x, y] of this.caseLinks) {
      const a = pos.get(x), b = pos.get(y);
      if (!a || !b || x === y) continue;
      g.globalAlpha = (inPath.has(x) && inPath.has(y) ? 1 - mix : dim) * Math.min(this.nodes.get(x).alpha, this.nodes.get(y).alpha);
      const q = this.curve(a, b, Math.min(Math.hypot(b.x - a.x, b.y - a.y) * 0.12, 22));
      g.beginPath(); g.moveTo(a.x, a.y); g.quadraticCurveTo(q.x, q.y, b.x, b.y); g.stroke();
      this.arrow(a, b, q, 14 * R, 9 * R);
    }

    // hosts
    const order = [...this.nodes.values()].sort((a, b) => a.ev - b.ev), labels = [];
    for (const n of order) {
      const lv = this.level(n.ev), inCase = this.caseHosts.has(n.id), want = (inCase ? 9 : 4.2 + 6.3 * lv) * R;
      n.r += (want - n.r) * 0.2;
      if (inPath.has(n.id)) continue;
      const { x, y } = pos.get(n.id), a = n.alpha * dim;
      g.globalAlpha = a;
      g.beginPath(); g.arc(x, y, n.r + 2, 0, 7); g.fillStyle = c.bg; g.fill();
      g.beginPath(); g.arc(x, y, n.r, 0, 7); g.fillStyle = inCase ? c.alarm : c.quiet; g.fill();
      if (!inCase && lv > 0.14) { g.globalAlpha = a * clamp(0.35 + (lv - 0.14) * 1.6, 0, 1); g.fillStyle = c.accent; g.fill(); g.globalAlpha = a; }
      if (inCase) { g.strokeStyle = c.alarm; g.lineWidth = 2 * R; g.beginPath(); g.arc(x, y, n.r + 4 * R, 0, 7); g.stroke(); }
      if (this.truth && n.truth) { g.strokeStyle = c.ink; g.lineWidth = 1.8 * R; this.diamond(x, y, n.r + 9 * R); g.stroke(); }
      const hot = this.hot?.id === n.id;
      if (hot) { g.strokeStyle = c.ink; g.lineWidth = 2 * R; g.beginPath(); g.arc(x, y, n.r + 3 * R, 0, 7); g.stroke(); }
      if (mix < 0.5 && (hot || this.few || inCase || lv > 0.28 || (this.truth && n.truth))) labels.push({ n, x, y, hot, rank: hot ? 9 : inCase ? 2 + lv : lv });
    }
    const boxes = [];
    for (const l of labels.sort((p, q) => q.rank - p.rank)) {
      const str = mid(l.n.id, 14), px = 12.5 * R;
      g.font = `600 ${px}px system-ui, "Segoe UI", sans-serif`;
      const w = g.measureText(str).width / 2 + 4, y = l.y + l.n.r + 12 * R, x = clamp(l.x, w, this.w - w), box = [x - w, y - 8 * R, x + w, y + 8 * R];
      if (!l.hot && boxes.some((b) => b[0] < box[2] && b[2] > box[0] && b[1] < box[3] && b[3] > box[1])) continue;
      boxes.push(box);
      g.globalAlpha = l.n.alpha * (1 - mix);
      this.text(str, x, y, px, 600, c.ink);
    }
    g.globalAlpha = 1;
    this.badges = [];
    if (this.focus) this.drawTrail(now, mix, pos);
  }

  drawTrail(now, mix, pos) {
    const g = this.cx, c = this.c, R = this.rem, f = this.focus, at = new Map(), to_ = this.places();
    f.ids.forEach((id) => {
      const to = to_.get(id), from = pos.get(id) || to;
      at.set(id, { x: from.x + (to.x - from.x) * mix, y: from.y + (to.y - from.y) * mix });
    });
    this.trail = at;
    const closed = f.verdict === "dismissed", main = closed ? c.quiet : c.alarm;
    const shown = (i) => (calm.matches || f.leaving ? 1 : clamp((now - f.at - MOVE_MS * 0.7 - i * f.pace) / f.pace, 0, 1)) * (f.leaving ? mix : 1);
    const rad = (f.ids.length > 12 ? 9 : 11) * R, marks = [], notes = [], line = f.cols.every((x) => x.length === 1), fan = new Map();
    for (const l of f.links) fan.set(l.a, (fan.get(l.a) || 0) + 1);
    for (const j of f.jumps) {
      const a = at.get(j.a), b = at.get(j.b), k = shown(j.n);
      if (!k || a === b) continue;
      g.globalAlpha = k * 0.9; g.strokeStyle = c.ink2; g.lineWidth = 2.2 * R; g.setLineDash([2, 7]);
      g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(b.x, b.y); g.stroke(); g.setLineDash([]);
      if (j.same && k === 1) notes.push([0.5, 0.3, 0.7].map((t) => ({ x: a.x + (b.x - a.x) * t, y: a.y + (b.y - a.y) * t })));
    }
    for (const l of f.links) {
      const a = at.get(l.a), b = at.get(l.b), k = shown(l.first), hot = l.nums.includes(this.hotStep + 1);
      if (!k) continue;
      g.globalAlpha = f.leaving ? mix : 1;
      g.strokeStyle = g.fillStyle = l.refused ? c.good : main; g.lineWidth = (hot ? 5 : 3) * R; if (l.refused) g.setLineDash([7, 6]);
      let m;
      if (l.a === l.b) {
        g.beginPath(); g.arc(a.x, a.y - rad - 9 * R, 10 * R, 0, 7 * k); g.stroke();
        m = { x: a.x, y: a.y - rad - 22 * R };
      } else {
        const L = Math.hypot(b.x - a.x, b.y - a.y), skip = line ? Math.abs(f.ids.indexOf(l.a) - f.ids.indexOf(l.b)) - 1 : 0;
        const back = f.links.some((o) => o.a === l.b && o.b === l.a);
        const q = this.curve(a, b, skip > 0 ? Math.min(L * 0.3, this.h * 0.34) * (b.x > a.x ? -1 : 1) : back ? 26 * R : 0);
        // draw the curve up to k with a split quadratic
        const q1 = { x: a.x + (q.x - a.x) * k, y: a.y + (q.y - a.y) * k }, q2 = { x: q.x + (b.x - q.x) * k, y: q.y + (b.y - q.y) * k };
        const e = { x: q1.x + (q2.x - q1.x) * k, y: q1.y + (q2.y - q1.y) * k };
        g.beginPath(); g.moveTo(a.x, a.y); g.quadraticCurveTo(q1.x, q1.y, e.x, e.y); g.stroke();
        g.setLineDash([]); if (k === 1) this.arrow(a, b, q, rad + 3 * R, 13 * R);
        // In a fan, numbers sit nearer the far end, where the lines have spread out.
        const t = fan.get(l.a) > 2 ? 0.62 : 0.5, v = 1 - t;
        m = { x: v * v * a.x + 2 * v * t * q.x + t * t * b.x, y: v * v * a.y + 2 * v * t * q.y + t * t * b.y };
      }
      g.setLineDash([]); marks.push({ l, m, k, hot });
    }
    g.globalAlpha = f.leaving ? mix : 1;
    const ys = [...at.values()].map((p) => p.y), mean = (Math.min(...ys) + Math.max(...ys)) / 2;
    f.ids.forEach((id, i) => {
      const { x, y } = at.get(id), first = f.links.find((l) => l.a === id || l.b === id), k = first && first.a === id ? 1 : shown(first ? first.first : 0), hot = this.hot?.id === id;
      g.beginPath(); g.arc(x, y, rad + 3 * R, 0, 7); g.fillStyle = c.bg; g.fill();
      const safe = f.links.every((l) => (l.a !== id && l.b !== id) || (l.b === id && l.refused));      // only refused logins led here
      g.beginPath(); g.arc(x, y, rad, 0, 7); g.fillStyle = k > 0.5 && !safe ? main : c.quiet; g.fill();
      if (i === 0) { g.beginPath(); g.arc(x, y, rad * 0.45, 0, 7); g.fillStyle = c.bg; g.fill(); }
      if (hot) { g.strokeStyle = c.ink; g.lineWidth = 2.5 * R; g.beginPath(); g.arc(x, y, rad + 4 * R, 0, 7); g.stroke(); }
      if (this.truth && f.truth.has(id)) { g.strokeStyle = c.ink; g.lineWidth = 2 * R; this.diamond(x, y, rad + 11 * R); g.stroke(); }
      const mark = this.truth && f.truth.has(id) ? 21 : 15, above = y < mean - 4 && i > 0, low = above ? y - rad - mark * R : y + rad + mark * R;
      g.font = `700 ${15 * R}px system-ui, "Segoe UI", sans-serif`;
      const name = mid(id, 15), half = g.measureText(name).width / 2 + 6;
      this.text(name, clamp(x, half, this.w - half), low, (f.ids.length > 12 ? 13 : 15) * R, 700, c.ink);
      if (i === 0 && f.cols[0].length === 1) this.text("start", x, low + 17 * R, 12.5 * R, 500, c.ink2);
    });
    for (const spots of notes) {
      const free = spots.find((p) => marks.every(({ m }) => Math.abs(m.x - p.x) > 62 * R || Math.abs(m.y - p.y) > 22 * R));
      if (free) this.text("same account", free.x, free.y, 12.5 * R, 600, c.ink2);
    }
    for (const { l, m, k, hot } of marks) {
      if (k < 0.5) continue;
      const str = runs(l.nums), px = 14 * R;
      g.font = `700 ${px}px system-ui, "Segoe UI", sans-serif`;
      const w = Math.max(g.measureText(str).width + 14 * R, 25 * R), hh = 25 * R;
      g.beginPath(); g.roundRect(m.x - w / 2 - 2, m.y - hh / 2 - 2, w + 4, hh + 4, hh); g.fillStyle = hot ? c.ink : c.bg; g.fill();
      g.beginPath(); g.roundRect(m.x - w / 2, m.y - hh / 2, w, hh, hh); g.fillStyle = l.refused ? c.good : main; g.fill();
      g.fillStyle = closed ? c.bg : c.onAlarm; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(str, m.x, m.y + R);
      if (this.truth && l.truth) { g.fillStyle = c.ink; this.diamond(m.x, m.y - hh / 2 - 10 * R, 6 * R); g.fill(); }
      this.badges.push({ x: m.x, y: m.y, step: l.nums[0] - 1 });
    }
    g.globalAlpha = 1;
  }

  // ---------- pointer ----------
  point(e) {
    const r = this.cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    let best = null, bd = 20 * this.rem;
    const f = this.focus && !this.focus.leaving;
    if (f) {
      for (const [id, p] of this.trail || []) { const d = Math.hypot(p.x - x, p.y - y); if (d < bd) { bd = d; best = { id }; } }
      for (const b of this.badges || []) { const d = Math.hypot(b.x - x, b.y - y); if (d < bd) { bd = d; best = { step: b.step }; } }
    } else for (const n of this.nodes.values()) { const p = this.slotXY(n), d = Math.hypot(p.x - x, p.y - y) - n.r; if (d < bd) { bd = d; best = { id: n.id }; } }
    this.setHover(best, e.clientX, e.clientY);
  }
  setHover(hot, x, y) {
    if (!hot && !this.hot) return;
    this.hot = hot;
    this.cv.style.cursor = hot?.id ? "pointer" : "default";
    this.onHover(hot, x, y);
    this.wake(100);
  }
}
