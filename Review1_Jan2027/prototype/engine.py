"""Live replay engine: real events, real model, real evidence flow. Nothing here is pre-scored."""
import json, os, sys
from collections import Counter, defaultdict
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "code"))
from trail.calibrate import RepeatDiscount, discount_all         # noqa: E402
from trail.cases import CaseBook                                 # noqa: E402
from trail.evidence import EvidenceFlow, p_to_e, trace            # noqa: E402
from trail.inject import STRATEGIES, plan_attack                  # noqa: E402
from trail.stream import Stream                                   # noqa: E402
from trail.swarm import fisher                                    # noqa: E402
from trail.tgn import Trail                                       # noqa: E402
from swarms import Swarms, many                                   # noqa: E402

VIEWS = ("source", "destination", "manner")
DAY = 86400
TIERS = (3, 30, 300, 3000)


def ago(s):
    s = float(s)
    return f"{s:.0f} seconds" if s < 120 else f"{s/60:.0f} minutes" if s < 7200 else f"{s/3600:.0f} hours" if s < 2 * DAY else f"{s/DAY:.0f} days"


class Engine(Swarms):
    PER_LOGIN = ("p", "e", "ec", "A", "parent", "e0", "ec0", "joint0", "joint")

    def __init__(self, folder, device=None):
        self.dir, self.device = folder, device or ("cuda" if torch.cuda.is_available() else "cpu")
        b = np.load(os.path.join(folder, "events.npz"), allow_pickle=False)
        self.info = json.load(open(os.path.join(folder, "info.json"), encoding="utf8"))
        names = json.load(open(os.path.join(folder, "names.json"), encoding="utf8"))
        self.hosts, self.creds, self.manner = names["hosts"], names["creds"], names["manner"]
        self.hid, self.cid = {h: i for i, h in enumerate(self.hosts) if h}, {c: i for i, c in enumerate(self.creds) if c}      # "" = free place for a name not seen yet
        self.own = bool(self.info.get("own")); self.nh, self.nu = len(self.hid), len(self.cid)
        self.code = {m.lower(): k for k, m in enumerate(self.manner)}
        self.machine = np.array(["$@" in c or c.endswith("$") for c in self.creds], dtype=bool)
        self.base = {k: b[k] for k in ("t", "src", "dst", "cred", "cat", "y")}
        self.cal = {k: b[k] for k in b.files if k.startswith("cal_")}
        self.rep0 = {k: b[k] for k in b.files if k.startswith("rep_")}
        self.prev = b["prev"]                                     # unique (cred, src, dst, count) of the day before
        ck = torch.load(os.path.join(folder, "model.pt"), map_location="cpu", weights_only=True)
        self.snap = torch.load(os.path.join(folder, "snapshot.pt"), map_location="cpu", weights_only=False)
        self.model = Trail(len(self.hosts), len(self.creds), ck["cat_sizes"], seed=ck.get("seed", 0), **ck["kw"])
        self.model.load_state_dict(ck["state"], strict=False)
        self.model.to(self.device).eval()
        self.params = sum(p.numel() for p in self.model.parameters())
        self.per_day, self.per_day_events = self.info.get("per_day", 20), self.info["events_per_day"]
        self.flow_kw = self.info["flow"]
        self.notes, self.ignore = {}, []
        self._usual()
        self.reset()
        self._new_flow().push(np.zeros(1), [0], [0], [0], np.ones(1), np.ones(1))      # compile now, so the first tick is not late

    # ---------- state ----------
    def _usual(self):
        self.usual_d, self.usual_c, self.nin, self.nout = defaultdict(Counter), defaultdict(Counter), Counter(), Counter()
        for u, s, d, n in self.prev.tolist():
            self.usual_d[s][d] += n; self.usual_c[s][u] += n; self.nin[d] += n; self.nout[s] += n

    @property
    def threshold(self):
        return max(self.per_day_events / self.per_day, 1.0)

    def reset(self):
        self.ev = {k: v.copy() for k, v in self.base.items()}
        n = len(self.ev["t"]); self.ev |= dict(camp=np.full(n, -1), agent=np.full(n, -1), order=np.zeros(n, int), refused=np.zeros(n, bool))      # drills only
        self.st = self._stream()
        self.model.attach(self.st, self.device).restore(self.snap)
        self.done, self.clock = 0, float(self.info["t0"])
        self.p, self.e, self.ec = np.ones((n, 3), np.float32), np.ones(n), np.ones(n)
        self.A, self.parent = np.zeros(n), np.full(n, -1, np.int64)
        self.facts, self.cases, self.attacks = {}, [], []
        self.e0, self.ec0 = np.ones(n), np.ones(n)               # evidence before the ignore rules
        self.joint0, self.joint = np.ones(n), np.ones(n)         # one p-value per login, for the swarm watch
        if not self.own:
            self.notes, self.ignore = {}, []
        self.flow, self.book, self.watch = self._new_flow(), CaseBook(), self._new_watch()
        self.rep = self._new_discount()
        self.alarms = self.surprising = 0
        self.touched = {}
        self.top, self.top_i, self.top_p = np.full(len(self.hosts), -np.inf), np.full(len(self.hosts), -1, np.int64), np.ones((len(self.hosts), 3))

    def _new_flow(self):
        return EvidenceFlow(len(self.hosts), len(self.creds), self.threshold, **self.flow_kw)

    def _new_discount(self):
        h = self.info.get("repeat")
        if not h:
            return None
        out = [RepeatDiscount(len(self.creds) if v == 0 else len(self.hosts), h, self.info.get("prior")) for v in range(3)]
        for v, q in enumerate(out):
            if f"rep_c_{v}" in self.rep0:
                q.C[:], q.T[:] = self.rep0[f"rep_c_{v}"], self.rep0[f"rep_t_{v}"]
        return out

    def _stream(self):
        e = self.ev
        return Stream(e["t"], e["src"], e["dst"], e["cred"], e["cat"][:, None], len(self.hosts), len(self.creds), self.model.cat_sizes)

    # ---------- scoring ----------
    def _pvalues(self, z, s, u):
        """p = (1 + #{earlier scores of the same group >= z}) / (1 + n), from the reference saved with the scenario."""
        m = self.machine[u].astype(int)
        at = lambda c, i: np.digitize(c[torch.as_tensor(i, device=self.device)].cpu().numpy(), TIERS) * 2 + m
        gs, gu = at(self.model.out_h, s), at(self.model.n_u, u)
        p = np.ones(z.shape)
        for v in range(z.shape[1]):
            g = gu if v == 0 else gs
            for k in np.unique(g):
                q = self.cal.get(f"cal_q_{v}_{k}"); c = self.cal.get(f"cal_c_{v}_{k}")
                if q is None:
                    q, c = self.cal[f"cal_q_{v}_all"], self.cal[f"cal_c_{v}_all"]
                w = g == k
                n = c[0]
                p[w, v] = (1 + np.r_[c, 0][np.searchsorted(q, z[w, v], side="left")]) / (1 + n)
        return p

    @torch.no_grad()
    def step(self, until, batch=2048):
        """Score every event up to `until` (log time). Returns indices of the new events."""
        first = self.done
        while self.done < (hi := int(np.searchsorted(self.ev["t"], until, side="right"))):
            stop = self._next_planted(hi)
            for i, j, seen in self._parts(self.done, stop, batch):
                self._score(i, j, seen)
            self.done = stop; self._enforce(stop - 1)
        self.clock = max(self.clock, float(until))
        return np.arange(first, self.done)

    def _score(self, i, j, seen):
        e = self.ev; s, d, u = e["src"][i:j], e["dst"][i:j], e["cred"][i:j]
        z = self.model.surprise(*self.model(i, j)).cpu().numpy()
        p = raw = self._pvalues(z, s, u)
        self._rank(i, s, z.sum(1), raw)
        if self.rep:
            p, _ = discount_all(p, e["t"][i:j], s, u, 0, 0, 0, states=self.rep)
        ev = p_to_e(p)
        self.p[i:j], self.e0[i:j], self.ec0[i:j], self.joint0[i:j] = p, ev.mean(1), ev[:, 1:].mean(1), fisher(p)
        self._quiet(i, j)
        self._facts(i, j, p_to_e(raw).max(1))
        if seen:
            self.model.observe(*seen)
        k = slice(i, j)
        A, alarm, parent = self.flow.push(e["t"][k], s, d, u, self.e[k], self.ec[k])
        self.A[k], self.parent[k] = A, parent
        self.surprising += int((self.e[k] > 20).sum())
        self._cases(i, alarm); self._swarm(i, j)

    def _parts(self, lo, hi, batch):
        """Which logins to score together, and when the memory may learn them. Own networks use fixed blocks, the same as in learning:
        a login is scored with the memory of the finished blocks, so live logins and an import of the same log give the same scores."""
        B = self.info.get("block")
        if not B:
            yield from ((i, j, (i, j)) for i, j in self.st.batches(lo, hi, batch))
            return
        while lo < hi:
            b = lo // B * B; j = min(b + B, hi)
            yield lo, j, (b, j) if j == b + B else None
            lo = j

    def _quiet(self, i, j):
        """Activity the analyst marked as expected adds no evidence. It is still scored, stored and shown."""
        self.e[i:j], self.ec[i:j], self.joint[i:j] = self.e0[i:j], self.ec0[i:j], self.joint0[i:j]
        for r in self.ignore:
            u, h = self.cid.get(r["account"]), self.hid.get(r["machine"])
            if u is not None and h is not None:
                k = np.flatnonzero((self.ev["cred"][i:j] == u) & (self.ev["src"][i:j] == h)) + i
                self.e[k], self.ec[k], self.joint[k] = np.minimum(self.e[k], 1), np.minimum(self.ec[k], 1), 1

    def set_ignore(self, rules):
        self.ignore = rules; self._quiet(0, self.done); self._again(True)

    def _rank(self, i, s, z, raw):
        """Keep the strangest login of every source machine: the daily review list (the ranking measured in the paper)."""
        o = np.lexsort((z, s)); last = o[np.r_[s[o][1:] != s[o][:-1], True]]; last = last[z[last] > self.top[s[last]]]
        self.top[s[last]], self.top_i[s[last]], self.top_p[s[last]] = z[last], i + last, raw[last]

    def review(self, k=10):
        """The k machines to look at first, by their strangest login. Needs no alarm. Results vary between trained models (see results/)."""
        out, n = [], self.done; bad = np.bincount(self.ev["src"][:n], self.ev["y"][:n] > 0, len(self.hosts))
        for h in np.argsort(-self.top, kind="stable")[:k + len(self.ignore)]:
            i = self.top_i[h]
            if np.isfinite(self.top[h]) and len(out) < k and not any(q["machine"] == self.hosts[h] and q["account"] == self.creds[self.ev["cred"][i]] for q in self.ignore):
                out.append(dict(host=self.hosts[h], reason=self.reason(self.top_i[h], self.top_p[h])[0], t=float(self.ev["t"][self.top_i[h]]), truth=int(bad[h]) if self.info["has_truth"] or self.attacks else None))
        return out

    def _facts(self, i, j, raw):
        """Remember, before the model is updated, what had been seen for each surprising event."""
        k = np.flatnonzero((self.e[i:j] > 3) | (self.ec[i:j] > 3) | (raw > 3)) + i
        if not len(k):
            return
        m, ix = self.model, torch.as_tensor(k, device=self.device)
        now, s, d, u, x = (c[ix - i] for c in m.rows(i, j)); x = x[:, 0]
        cols = []
        for tab, a, b in ((m.us, u, s), (m.sd, s, d), (m.ud, u, d)):
            n, ok = tab.index(a, b)
            cols += [torch.where(ok, tab.cnt[n], 0.0), now - tab.last[n]]
        tt = m.tab[0][0][s]
        cols += [tt.gather(1, x[:, None])[:, 0], tt.sum(1), m.out_h[s], m.n_u[u]]
        for r, row in zip(k, torch.stack(cols, 1).cpu().numpy()):
            self.facts[int(r)] = row

    # ---------- words ----------
    def reason(self, i, p=None, swarm=False):
        e, f, p = self.ev, self.facts.get(int(i)), self.p[i] if p is None else p
        u, s, d = self.creds[e["cred"][i]], self.hosts[e["src"][i]], self.hosts[e["dst"][i]]
        v = int(np.argmin(p))
        if f is None or p.min() > 0.02:
            return f"{u} went from {s} to {d}; ordinary on its own, but {'it happened together with the others' if swarm else 'it continues the trail'}.", VIEWS[v]
        us, us_dt, sd, sd_dt, ud, _, same, total, n_s, n_u = f
        if v == 0:
            txt = (f"{u} has never logged in from {s} before." if us == 0 else
                   f"{s} is an unusual starting point for {u}: {us:,.0f} of its {n_u:,.0f} earlier logins." if us >= 10 and us < 0.3 * n_u else
                   f"{u} does use {s}, but not at this point: the login breaks its recent pattern." if us >= 10 else
                   f"{u} rarely uses {s}: {us:.0f} earlier time{'s' if us != 1 else ''}, last {ago(us_dt)} ago.")
        elif v == 1:
            txt = (f"{s} has never connected to {d} before" + (f", and {u} has never used {d} either." if ud == 0 else f", although {u} has used {d} {ud:.0f} times.")
                   if sd == 0 else f"{u} has never logged in to {d} before, although {s} connects to it." if ud == 0 else
                   f"{d} is an unusual next stop for {s}: {sd:,.0f} of its {n_s:,.0f} earlier logins." if sd >= 10 and sd < 0.3 * n_s else
                   f"{s} does connect to {d}, but not at this point: the login breaks the recent pattern of {u}." if sd >= 10 else f"{s} rarely connects to {d}: {sd:.0f} earlier time{'s' if sd != 1 else ''}, last {ago(sd_dt)} ago.")
        else:
            txt = (f"{self.manner[e['cat'][i]]} is unusual here: {same:.0f} of {total:.0f} earlier logins from {s} used it." if same < 0.2 * total else
                   f"{self.manner[e['cat'][i]]} does not fit how {u} and {s} usually log in to machines like {d}.")
        return txt, VIEWS[v]

    def event(self, i, truth=True):
        e = self.ev
        y = bool(e["y"][i]) if self.info["has_truth"] or e["camp"][i] >= 0 else None
        return dict(i=int(i), t=float(e["t"][i]), src=self.hosts[e["src"][i]], dst=self.hosts[e["dst"][i]], cred=self.creds[e["cred"][i]],
                    kind=self.manner[e["cat"][i]].replace(" (failed)", ""), ok="(failed)" not in self.manner[e["cat"][i]],
                    p=dict(zip(VIEWS, (float(x) for x in self.p[i]))), e=float(max(self.e[i], self.ec[i])), evidence=float(self.A[i]), truth=y, refused=bool(e["refused"][i]))

    # ---------- cases ----------
    def _cases(self, lo, alarm):
        """Alarms open or join cases; later surprising logins can extend an open case (see trail/cases.py)."""
        e = self.ev; row = lambda k: (int(k), int(e["src"][k]), int(e["dst"][k]), int(e["cred"][k])); sup = np.maximum(self.e, self.ec)[lo:lo + len(alarm)]
        for h in np.flatnonzero(alarm | (sup >= self.book.level)):
            i = lo + int(h); t = float(e["t"][i])
            c = self.book.alarm(i, t, [row(k) for k in trace(i, self.parent)]) if alarm[h] else self.book.follow(i, t, *row(i)[1:])
            if c is None:
                continue
            if "id" not in c:
                c.update(id=f"case-{i}", evidence=0.0); self.cases.append(c)
            c["evidence"] = max(c["evidence"], float(self.A[i])); self.alarms += bool(alarm[h]); self.touched[c["id"]] = c
            for a in self.attacks:
                if a["caught_case"] is None and any(e["camp"][k] == a["id"] for k in c["steps"]):
                    a.update(caught_case=c["id"], caught_at=t, caught_hops=int(np.sum((e["camp"][: i + 1] == a["id"]) & (e["order"][: i + 1] > 0))))

    def _key(self, k):
        e = self.ev; return f"{int(e['t'][k])}|{self.creds[e['cred'][k]]}|{self.hosts[e['src'][k]]}|{self.hosts[e['dst'][k]]}"

    def _keys(self, c):
        return {self._key(k) for k in c["steps"]}

    def note(self, c):
        if self.notes:
            k = self._keys(c) if self.notes else (); n = next((n for n in self.notes.values() if not k.isdisjoint(n["steps"])), None)
            return n or {}
        return {}

    def set_note(self, cid, verdict, note, at):
        c = next(c for c in self.cases if c["id"] == cid); old = self.note(c)
        log = old.get("log", []) + ([dict(at=at, verdict=verdict, note=note)] if (verdict, note) != (old.get("verdict", "open"), old.get("note", "")) else [])
        self.notes = {k: n for k, n in self.notes.items() if n is not old}
        self.notes[cid] = dict(verdict=verdict, note=note, log=log, steps=sorted(self._keys(c)))
        if (verdict == "confirmed") != (old.get("verdict") == "confirmed"): self._recount()

    def summary(self, c):
        e, st, sw = self.ev, sorted(c["steps"]), bool(c.get("swarm"))
        best = max(st, key=lambda k: max(self.e[k], self.ec[k]))
        hosts = {int(x) for k in st for x in (e["src"][k], e["dst"][k])}
        src = Counter(int(e["src"][k]) for k in st).most_common(1)[0][0]; cred = Counter(int(e["cred"][k]) for k in st).most_common(1)[0][0]
        n = self.note(c)
        creds = len({int(e["cred"][k]) for k in st})
        title = (f"{self.hosts[src]} reached {many(len({int(e['dst'][k]) for k in st if not e['refused'][k]}), 'machine')}" + (f" with {creds} accounts" if creds > 1 else f" as {self.creds[cred]}"))
        if sw: title = self.swarm_title(c)
        return dict(id=c["id"], swarm=sw, opened=c["opened"], updated=c["updated"], evidence=c["evidence"], threshold=self.threshold, steps=len(st), hosts=len(hosts),
                    lead_host=self.hosts[src], lead_cred=self.creds[cred], verdict=n.get("verdict", "open"), title=title, best=int(best), times=c["evidence"] / self.threshold, drill=bool((e["camp"][st] >= 0).any()), first=float(e["t"][st[0]]))

    def case(self, cid):
        c = next((c for c in self.cases if c["id"] == cid), None)
        if c is None:
            return None
        st, sw = sorted(c["steps"]), bool(c.get("swarm")); path = []
        for k in st[:60]:
            r, v = self.reason(k, swarm=sw); path.append({**self.event(k), "reason": r, "view": v, "counted": not sw or k in c["core"], "agent": int(self.ev["agent"][k])})
        s = self.summary(c)
        first, last = self.ev["t"][st[0]], self.ev["t"][st[-1]]
        why = [f"{len(st)} linked logins in {ago(last - first)} touch {s['hosts']} machines.",
               f"Together they are {c['evidence'] / self.threshold:,.1f} times the alert line, which is set for about {self.per_day} alerts a day.",
               f"Strongest step: {self.reason(s['best'])[0]}"]
        return {**s, "note": self.note(c).get("note", ""), "log": self.note(c).get("log", []), "path": path, "why": self.swarm_why(c) if sw else why, "todo": self.swarm_todo(c) if sw else self.todo(st), "timeline_from": float(first), "timeline_to": float(last),
                "watch": self.swarm_view(c) if sw else None, "linked": not sw or self.linked(c), "measures": self.measures(c), "attack": next((d for d, a in zip(self.drills(), self.attacks) if cid in (d["caught_case"], a["caught_case"])), None)}

    def todo(self, st):
        """Plain next steps for the analyst, made from the machines and accounts in the case."""
        e = self.ev; names = lambda ids, src, n=5: ", ".join(src[k] for k in ids[:n]) + (f" and {len(ids) - n} more" if len(ids) > n else "")
        first, hosts = self.hosts[e["src"][st[0]]], list(dict.fromkeys(int(x) for k in st for x in (e["src"][k], e["dst"][k])))
        people = [u for u in dict.fromkeys(int(e["cred"][k]) for k in st) if not self.machine[u]]
        out = [f"Ask the owner of {names(people, self.creds)} whether they made these logins." if people else f"The logins use machine accounts. Ask who manages {first} what ran there.",
               f"Look at {first} first. The trail starts there.",
               f"If this was not expected, disconnect {names(hosts, self.hosts)} from the network."]
        return out + ([f"Reset the password of {names(people, self.creds)}, and sign out its open sessions."] if people else []) + [f"Check {self.hosts[e['dst'][st[-1]]]} for new files, services or scheduled tasks. It is the last machine reached."]

    def append(self, rows):
        """Add new logins (time in seconds on this log's clock, account, source, destination, manner text) after everything known."""
        ids, n = [], len(self.ev["t"]); last = float(self.ev["t"][-1]) if n else float(self.info["t0"])
        for t, u, s, d, m in rows:
            a = [self._name(u, "u"), self._name(s, "h"), self._name(d, "h")]
            last = max(last, float(np.floor(t)))                 # a late log line counts as arriving now: the past is never rewritten
            ids.append((last, *a, self.code.get(m.lower(), len(self.manner) - 1)))
        x = np.array(ids, np.int64).reshape(-1, 5); add = lambda k, v: np.r_[self.ev[k], v.astype(self.ev[k].dtype)]
        self.ev = dict(t=add("t", x[:, 0]), src=add("src", x[:, 2]), dst=add("dst", x[:, 3]), cred=add("cred", x[:, 1]), cat=add("cat", x[:, 4]), y=add("y", np.zeros(len(x))), camp=add("camp", np.full(len(x), -1)),
                       agent=add("agent", np.full(len(x), -1)), order=add("order", np.zeros(len(x))), refused=add("refused", np.zeros(len(x))))
        self._grow(len(x)); self.st = self._stream(); self.model.replace_tail(self.st, self.done)
        self.info["t1"] = max(self.info["t1"], last)
        return len(x)

    def _name(self, x, kind):
        names, at = (self.hosts, self.hid) if kind == "h" else (self.creds, self.cid)
        if x not in at:
            k = self.nh if kind == "h" else self.nu
            if k >= len(names):
                raise ValueError("This network has grown beyond its free places. Import the full log again to make more room.")
            names[k] = x; at[x] = k
            if kind == "h": self.nh += 1
            else: self.nu += 1; self.machine[k] = "$@" in x or x.endswith("$")
        return at[x]

    def _grow(self, m):
        grow = lambda a, v: np.concatenate([a, np.full((m, *a.shape[1:]), v, a.dtype)])
        self.p, self.e, self.ec, self.A, self.parent = grow(self.p, 1), grow(self.e, 1), grow(self.ec, 1), grow(self.A, 0), grow(self.parent, -1)
        self.e0, self.ec0, self.joint0, self.joint = grow(self.e0, 1), grow(self.ec0, 1), grow(self.joint0, 1), grow(self.joint, 1)

    def set_budget(self, per_day):
        """Recompute alarms for everything seen so far under the new threshold. Scores do not change."""
        self.per_day = int(per_day); self._again()

    def _again(self, swarms=False):
        """Find all cases again. The swarm watch does not depend on the alert budget, so its cases stay unless the scores of logins changed."""
        keep = [] if swarms else [c for c in self.cases if c.get("swarm")]
        self.flow, self.book, self.cases, self.alarms = self._new_flow(), CaseBook(), keep, sum(len(c["alarms"]) for c in keep)
        for a in self.attacks:
            if a["caught_case"] not in [c["id"] for c in keep]: a["caught_case"] = None
        k = slice(0, self.done); e = self.ev
        A, alarm, self.parent[k] = self.flow.push(e["t"][k], e["src"][k], e["dst"][k], e["cred"][k], self.e[k], self.ec[k])
        self.A[k] = A
        for c in keep: c["evidence"] = self.threshold * c["peak"]["value"] / max(c["peak"]["line"], 1)
        self._cases(0, alarm)
        if swarms:
            self.watch = self._new_watch(); self._swarm(0, self.done)

    # ---------- attack launcher ----------
    def inject(self, strategy, hops, gap, start=None, seed=None):
        if strategy not in STRATEGIES:
            raise ValueError("unknown strategy")
        land, _, user_ok, t0, m = self._ground()
        if start is not None:
            if start not in self.hid:
                raise ValueError("unknown start host")
            start = self.hid[start]
        path, side = plan_attack(np.random.default_rng(seed), strategy, int(hops), t0, land, user_ok, m["NTLM / Network"], m["Kerberos / Network"], start, gap)
        n = len(path); return self._plant(path + side, np.zeros(n + len(side), int), np.r_[np.arange(1, n + 1), np.zeros(len(side), int)],
                                          dict(strategy=strategy, path=[self.hosts[path[0][1]]] + [self.hosts[r[2]] for r in path], credential=self.creds[path[0][3]], hops=n))

    def timeline(self, bins=96):
        """Logins and the highest suspicion per time slice, for the activity strip."""
        t0, t1, n = float(self.info["t0"]), float(self.info["t1"]), self.done
        b = np.clip(((self.ev["t"][:n] - t0) / max(t1 - t0, 1) * bins).astype(int), 0, bins - 1); top = np.zeros(bins)
        np.maximum.at(top, b, self.A[:n]); top /= self.threshold
        for c in self.cases:
            for a in c["alarms"] if c.get("swarm") else ():
                k = b[a["row"]]; top[k] = max(top[k], a["value"] / max(a["line"], 1))
        return dict(t0=t0, t1=t1, logins=np.bincount(b, minlength=bins).tolist(), level=top.round(3).tolist())

    def machines(self, q="", k=100):
        """All machines, strangest first. q filters by name."""
        q = q.strip().upper(); n = self.done; out_n = np.bincount(self.ev["src"][:n], minlength=len(self.hosts)); in_n = np.bincount(self.ev["dst"][:n], minlength=len(self.hosts))
        ok = np.flatnonzero((out_n + in_n > 0) & (np.array([q in h.upper() for h in self.hosts]) if q else True)); o = ok[np.argsort(-self.top[ok], kind="stable")]; cases = Counter(h for c in self.listed() for h in c["hosts"])
        return dict(total=len(ok), rows=[dict(host=self.hosts[h], out=int(out_n[h]), into=int(in_n[h]), cases=cases[int(h)], t=float(self.ev["t"][self.top_i[h]]) if self.top_i[h] >= 0 else None,
                    reason=self.reason(self.top_i[h], self.top_p[h])[0] if self.top_i[h] >= 0 else None) for h in o[:k]])

    def host(self, name):
        h = self.hid[name]; e = self.ev; n = self.done
        at = np.flatnonzero((e["src"][:n] == h) | (e["dst"][:n] == h))
        top = lambda c, names: [dict(id=names[k], count=int(v)) for k, v in c.most_common(6)]
        return dict(id=name, evidence=float(self.flow.host_evidence(self.clock)[h]), logins_in=int(self.nin[h] + (e["dst"][:n] == h).sum()), logins_out=int(self.nout[h] + (e["src"][:n] == h).sum()),
                    usual_destinations=top(self.usual_d[h], self.hosts), usual_credentials=top(self.usual_c[h], self.creds), recent=[self.event(i) for i in at[-12:][::-1]],
                    cases=[dict(id=c["id"], title=self.summary(c)["title"]) for c in self.listed() if h in c["hosts"]], odd=self.reason(self.top_i[h], self.top_p[h])[0] if np.isfinite(self.top[h]) else None)
