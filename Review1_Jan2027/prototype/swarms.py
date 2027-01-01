"""The second detector in the console: many odd logins at once that no trail connects, and what would stop them.

Detection is trail/swarm.py, the same code as in the experiments. Drills are planned by trail/swarm_sim.py.
TRAIL never changes a real network. For a real case it shows measures, what each would cost ordinary users, and a script to review.
In a drill it plays out what the measures would have done to the made-up attack.
"""
import os, re, time
from collections import Counter
import numpy as np
from trail.inject import Landscape
from trail.swarm import HOUR, WEEK, WINDOW, SwarmWatch, record
from trail.swarm_sim import plan_swarm

HOLD, LEAST, FLOOR = 7200, 24, 3      # a response lasts two hours; hours of logins needed before the first alarm; smallest swarm that is reported
SWARMS = {"message_board": ("An account each", "Every agent gets its own stolen account, its own machine and its own targets. Nothing links them."),
          "shared_key": ("One shared account", "All agents use the same stolen account, each from a different machine."),
          "mimic": ("Copies of normal logins", "Every agent repeats a login that its account made before. The hardest case: expect a miss.")}
SAFE = re.compile(r"[A-Za-z0-9._$-]{1,64}")
list_of = lambda x, n=5: ", ".join(x[:n]) + (f" and {len(x) - n} more" if len(x) > n else "")
many = lambda n, one, more=None: f"{n:,} {one if n == 1 else more or one + 's'}"


class Swarms:
    """Mixed into Engine (engine.py)."""

    # ---------- detection ----------
    def _new_watch(self):
        """History = the hours before this log part: counted in the experiment for the demo days, in the learning part for your own networks."""
        f, past, n = os.path.join(self.dir, "swarm.npz"), None, self.per_day_events
        if os.path.exists(f):
            b = np.load(f); past, n = (int(b["h0"]), b["logins"], b["peaks"]), float(b["per_day"])
        return SwarmWatch(n, len(self.hosts), len(self.creds), past, least=LEAST, floor=FLOOR)

    def _swarm(self, i, j):
        """Feed logins i..j to the watch. Its alarms open or extend swarm cases."""
        e, k = self.ev, slice(i, j)
        for c in self.watch.push(i, e["t"][k], e["src"][k], e["cred"][k], self.joint[k], self._known(i, j)):
            if "id" not in c:
                c.update(id=f"swarm-{c['first']}", swarm=True, seen=0); self.cases.append(c)
            c["hosts"] = {int(x) for r in c["steps"] for x in (e["src"][r], e["dst"][r])}
            c["peak"] = a = max(c["alarms"], key=lambda a: a["value"] / max(a["line"], 1)); c["evidence"] = self.threshold * a["value"] / max(a["line"], 1)
            for a in c["alarms"][c["seen"]:]:                          # a drill counts as caught when it makes up at least half of an alarm, as in the paper
                for x in self.attacks:
                    if x["caught_case"] is None and (e["camp"][a["members"]] == x["id"]).mean() >= .5:
                        x.update(caught_case=c["id"], caught_at=a["t"], caught_hops=int(np.sum(e["camp"][:a["row"] + 1] == x["id"])))
            self.alarms += len(c["alarms"]) - c["seen"]; c["seen"] = len(c["alarms"]); self.touched[c["id"]] = c

    def _known(self, i, j):
        """Logins that are an attack for sure: made up in a drill, or part of a case that you confirmed. They are left out of the record of normal hours."""
        bad = self.ev["camp"][i:j] >= 0; keys = {k for n in self.notes.values() if n["verdict"] == "confirmed" for k in n["steps"]}
        if keys:
            odd = np.flatnonzero(self.joint[i:j] <= self.watch.cut[1]); bad[odd] |= np.array([self._key(i + x) in keys for x in odd], bool)
        return bad

    def _recount(self):
        """After a decision, count the hours of this log part again. Alarms that were raised stay as they are."""
        k, w, cases = slice(0, self.done), self._new_watch(), self.watch.cases; w.push(0, self.ev["t"][k], self.ev["src"][k], self.ev["cred"][k], self.joint[k], self._known(0, self.done))
        w.cases, self.watch = cases, w

    def twin(self, c):
        """A trail case that already holds most of this swarm case. Then only the trail is listed."""
        if not c.get("swarm"): return None
        core = set(c["core"]); return next((p for p in self.cases if not p.get("swarm") and 2 * len(core & p["steps"]) >= len(core)), None)

    def listed(self):
        return [c for c in self.cases if self.twin(c) is None]

    def _limit(self, now):
        w = self.watch
        if w.h0 is None or now < w.h0 * HOUR: return np.full(2, np.inf), 0
        c = min(int(now // HOUR) - w.h0, len(w.logins)); return record(np.array(w.logins[:c]), np.array(w.peaks[:c]).reshape(-1, 2), c, w._busy(now), w.similar)

    def gauge(self):
        """Both counters at this moment, and what they have to beat."""
        w = self.watch; r = w.rows[w.rows[:, 0] > self.clock - WINDOW]; us, uu = set(), set()
        for _, s, u, p, *_ in r[np.argsort(r[:, 3], kind="stable")]:
            if p <= w.cut[0] and s not in us and u not in uu: us.add(s); uu.add(u)
        per = Counter(u for _, u in {(s, u) for _, s, u, *_ in r}); line, known = self._limit(self.clock)
        return dict(now=[len(us), max(per.values(), default=0)], line=[int(max(x, FLOOR - 1)) for x in line] if known else None, hours=known, needed=LEAST, bound=round(48 / (known + 1), 2))

    # ---------- words and pictures ----------
    def _who(self, c):
        """Accounts and source machines that an alarm counted, in the order they were counted."""
        rows = sorted(c["core"] if c.get("swarm") else c["steps"]); once = lambda col: list(dict.fromkeys(int(self.ev[col][r]) for r in rows))
        return once("cred"), once("src")

    def swarm_title(self, c):
        u, s = self._who(c)
        return f"{self.creds[u[0]]} used from {many(len(s), 'machine')} at once" if len(u) == 1 else f"Swarm: {many(len(u), 'account')} on {many(len(s), 'machine')} at once"

    def linked(self, c):
        """Do the logins of this case hang together? Then they can be drawn as a trail, with a dotted line where a step is missing."""
        parts = []
        for r in c["steps"]:
            a = {int(self.ev["src"][r]), int(self.ev["dst"][r])}; hit = [g for g in parts if g & a]; parts = [g for g in parts if not g & a] + [a.union(*hit)]
        return len(c["steps"]) > 1 and len(parts) <= min(3, max(1, len(c["steps"]) // 2))

    def swarm_view(self, c):
        """The picture of the record rule: the highest count of every hour of the last week, which hours are similar, and the count now."""
        a, w = c["peak"], self.watch; v, h = a["kind"], int(a["t"] // HOUR) - w.h0; lo = max(0, h - WEEK)
        n, p = np.array(w.logins[lo:h]), np.array(w.peaks[lo:h]).reshape(-1, 2)[:, v]; same = np.zeros(len(n), bool)
        same[np.argsort(np.abs(np.log(np.maximum(n, 1)) - np.log(max(a["busy"], 1))), kind="stable")[:w.similar]] = True
        return dict(kind=v, value=a["value"], line=int(a["line"]), hours=a["hours"], at=a["t"], bars=p.tolist(), same=same.tolist(), start=float((lo + w.h0) * HOUR), bound=round(48 / (a["hours"] + 1), 2))

    def swarm_why(self, c):
        a = c["peak"]; u, s = self._who(c); k = max(a["members"], key=lambda r: max(self.e[r], self.ec[r])); twice = len({int(self.ev["cred"][r]) for r in c["steps"]}) < len(c["steps"])
        return [f"{a['value']} unusual logins within 30 minutes used {a['value']} different accounts on {a['value']} different machines." if a["kind"] == 0 else f"{self.creds[int(self.ev['cred'][a['row']])]} made unusual logins from {a['value']} different machines within 30 minutes.",
                f"In the {a['hours']} most similar hours of the last week {'there were never more than' if a['kind'] == 0 else 'no account did this from more than'} {a['line']:.0f} {'at once' if a['kind'] == 0 else 'machines'}. Without an attack, a new record like this comes up at most once in {a['hours'] + 1} hours.",
                "Most of these accounts and machines appear only once, so there is no trail to follow. Only the number at the same time gives it away." if a["kind"] == 0 and not twice else "Every single login could be explained. All of them together could not.",
                f"Strangest login: {self.reason(k, swarm=True)[0]}"]

    def swarm_todo(self, c):
        u, s = self._who(c); people = [self.creds[x] for x in u if not self.machine[x]]
        one = len(u) == 1
        return ["Stop it first, ask later. " + ("One person rarely works from that many machines at once." if one else "A swarm is finished within minutes."), f"Lock {list_of(people, 4)}." if people else "The logins use machine accounts. Ask who manages these machines what ran there.",
                "Ask for a second factor on every unusual login for two hours. This also stops agents that TRAIL has not seen yet.",
                f"Call {'the owner of ' + self.creds[u[0]] if one else 'two or three owners of these accounts'} and ask whether they made the logins at {self._clock(c['peak']['t'])}.",
                "Find out where the password or key of this account was stored. It probably leaked there." if one else "Find out what these accounts have in common, for example one machine or one application where all of them were used. They probably leaked there.",
                f"Check {list_of([self.hosts[x] for x in s], 4)} for new services, scheduled tasks and keys."]

    def _clock(self, t):
        z = self.info.get("epoch0"); return time.strftime("%H:%M", time.localtime(z + t) if z is not None else time.gmtime(t % 86400))

    # ---------- response ----------
    def measures(self, c):
        """What could stop this case, and what each measure would have cost ordinary users in the last hour."""
        e, n = self.ev, self.done; k = np.arange(np.searchsorted(e["t"][:n], self.clock - HOUR), n); k = k[(e["camp"][k] < 0) & ~np.isin(k, list(c["steps"]))]
        u, s = self._who(c); people = [x for x in u if not self.machine[x]]; by_u, by_s = Counter(e["cred"][k].tolist()), Counter(e["src"][k].tolist()); odd = k[self.joint[k] <= self.watch.cut[1]]
        row = lambda ids, names, by: [dict(name=names[x], logins=by[x]) for x in ids]
        return dict(accounts=row(people, self.creds, by_u), skipped=len(u) - len(people), machines=row(s, self.hosts, by_s), asked=len(odd), asked_accounts=len(set(e["cred"][odd].tolist())), script=self.script(c["id"], [self.creds[x] for x in people]), hold=HOLD)

    def script(self, cid, accounts):
        """PowerShell for a Windows domain, to be read before use. -WhatIf makes it harmless until someone removes it. Names come from logs, so only plain names are written into it."""
        good, odd = [], 0
        for a in accounts:
            name, _, dom = a.partition("@"); dom = dom if dom != "?" else ""
            if SAFE.fullmatch(name) and (not dom or SAFE.fullmatch(dom)): good.append((name, dom))
            else: odd += 1
        out = [f"# TRAIL, {cid}: lock the accounts of this case. Read it before you run it.", "# -WhatIf only shows what would happen. Remove -WhatIf to lock the accounts.", "# Undo: the same lines with Enable-ADAccount."]
        out += [f"Disable-ADAccount -Identity '{n}'" + (f" -Server '{d}'" if d else "") + " -WhatIf" for n, d in good]
        return "\n".join(out + ([f"# {many(odd, 'account')} with unusual characters in the name must be locked by hand."] if odd else []))

    def respond(self, cid, lock=True, isolate=False, check=True, delay=0):
        """Drills only: from now (plus the time a person needs) the measures apply to the made-up attack."""
        a = next((a for a in self.attacks if a["caught_case"] == cid or self._real(a) == cid), None)
        if a is None: raise ValueError("TRAIL does not change a real network. Use the script.")
        if not (lock or isolate or check): raise ValueError("Choose at least one measure.")
        a["response"] = dict(lock=bool(lock), isolate=bool(isolate), check=bool(check), delay=int(delay), pressed=self.clock, start=self.clock + int(delay), until=self.clock + int(delay) + HOLD)
        return a

    def _real(self, a):
        """The case on screen for a caught drill: if a trail case covers the swarm case, that one."""
        c = next((c for c in self.cases if c["id"] == a["caught_case"]), None); t = self.twin(c) if c else None
        return t["id"] if t else a["caught_case"]

    def _next_planted(self, hi):
        """With a response running, logins are checked up to the next planted one, so that it can be refused before the attack goes on."""
        on = [a["id"] for a in self.attacks if a["response"]]
        if not on: return hi
        k = np.flatnonzero(np.isin(self.ev["camp"][self.done:hi], on)); return self.done + int(k[0]) + 1 if len(k) else hi

    def _enforce(self, k):
        """Is this planted login refused? An agent that is refused once makes no later login, because it never got in."""
        e = self.ev; a = next((a for a in self.attacks if a["id"] == e["camp"][k]), None) if k >= 0 else None
        if not a or not a["response"] or not self._refused(k, a): return
        e["refused"][k] = True; later = np.flatnonzero((e["camp"][k + 1:] == a["id"]) & (e["agent"][k + 1:] == e["agent"][k])) + k + 1
        if len(later):
            a["never"] += int((e["order"][later] > 0).sum()); keep = np.ones(len(e["t"]), bool); keep[later] = False
            self.ev = {n: v[keep] for n, v in e.items()}
            for n in self.PER_LOGIN: setattr(self, n, getattr(self, n)[keep])
            self.st = self._stream(); self.model.replace_tail(self.st, self.done)

    def _held(self, a):
        """Accounts and machines that the response holds, with the time from which each is held."""
        r, c = a["response"], next(c for c in self.cases if c["id"] == self._real(a)); e, us, ss = self.ev, {}, {}
        for k, t in (c["core"].items() if c.get("swarm") else ((k, 0) for k in c["steps"])):
            at = max(t, r["pressed"]) + r["delay"]; u, s = int(e["cred"][k]), int(e["src"][k])
            if not self.machine[u]: us[u] = min(at, us.get(u, np.inf))
            ss[s] = min(at, ss.get(s, np.inf))
        return us if r["lock"] else {}, ss if r["isolate"] else {}

    def _refused(self, k, a):
        e, r, (us, ss) = self.ev, a["response"], self._held(a); t = float(e["t"][k])
        return bool(t <= r["until"] and (t > us.get(int(e["cred"][k]), np.inf) or t > ss.get(int(e["src"][k]), np.inf) or r["check"] and t > r["start"] and self.joint[k] <= self.watch.cut[1]))

    def drills(self):
        """Every made-up attack: how far it got, when it was caught, what a response did to it and to ordinary users."""
        e, n, out = self.ev, self.done, []
        for a in self.attacks:
            k = np.flatnonzero((e["camp"] == a["id"]) & (e["order"] > 0)); past = k[k < n]; no = e["refused"][past]
            d = {x: a[x] for x in ("id", "strategy", "credential", "path", "starts_at", "ends_at", "hops", "caught_at", "caught_hops", "response", "never", "share")} | dict(caught_case=self._real(a), made=int((~no).sum()), refused=int(no.sum()))
            if a["agents"]:
                was, out_ = np.bincount(e["agent"][past[~no]], minlength=a["agents"]), np.bincount(e["agent"][past[no]], minlength=a["agents"])
                d["agents"] = ["stopped" if y else "done" if x >= a["each"] else "on" if x else "wait" for x, y in zip(was, out_)]
            if a["response"]:
                r = a["response"]; b = np.arange(*np.searchsorted(e["t"][:n], [r["start"], r["until"]], side="right")); b = b[e["camp"][b] < 0]; us, ss = self._held(a)
                odd = b[self.joint[b] <= self.watch.cut[1]] if r["check"] else b[:0]; late = lambda col, held: int(sum(e["t"][x] > held[int(e[col][x])] for x in b[np.isin(e[col][b], list(held))]))
                d["price"] = dict(asked=len(odd), asked_accounts=len(set(e["cred"][odd].tolist())), locked=late("cred", us), isolated=late("src", ss), minutes=max(0, round((min(self.clock, r["until"]) - r["start"]) / 60)))
            out.append(d)
        return out

    # ---------- drill ----------
    def inject_swarm(self, share="message_board", agents=24, each=2, minutes=10, seed=None):
        """A made-up swarm in the next minutes: `agents` agents make `each` logins, all within `minutes`."""
        if share not in SWARMS: raise ValueError("unknown kind of swarm")
        if share == "mimic": each = 1
        land, host_ok, user_ok, t0, manner = self._ground(); tri = self.prev[:, :3]; tri = tri[host_ok[tri[:, 1]] & host_ok[tri[:, 2]] & (tri[:, 1] != tri[:, 2])]
        cell = dict(mode=share, agents=agents, steps=agents * each, length=minutes * 60)
        try: rows = plan_swarm(np.random.default_rng(seed), cell, t0, land, tri, user_ok, np.zeros(0, int), manner["NTLM / Network"], manner["Kerberos / Network"])
        except (ValueError, IndexError, StopIteration, RuntimeError): raise ValueError(f"it has too few machines or accounts for {agents} agents")
        R = np.array(rows, np.int64); accounts = len(np.unique(R[:, 3]))
        return self._plant(R[:, :5], R[:, 5], R[:, 6], dict(strategy="swarm", share=share, path=None, credential=self.creds[rows[0][3]] if accounts == 1 else f"{accounts} different accounts", hops=len(rows), agents=int(agents), each=int(each)))

    def _ground(self):
        """What an intruder could know: the logins of the day before."""
        host_ok = np.array([bool(h) if self.own else h.startswith("C") for h in self.hosts]); user_ok = np.array([bool(c) and not self.machine[k] if self.own else c.startswith("U") and "@" in c for k, c in enumerate(self.creds)])
        land = Landscape(self.prev[user_ok[self.prev[:, 0]]] if self.own else self.prev, host_ok)
        return land, host_ok, user_ok, max(self.clock, self.ev["t"][self.done - 1] if self.done else 0) + 30, {n: k for k, n in enumerate(self.manner)}

    def _plant(self, rows, agent, order, rec):
        """Put made-up logins (time, source, destination, account, manner) between the coming ones."""
        rows = np.asarray(rows, np.int64); cid, e, n = len(self.attacks), self.ev, self.done; t = np.r_[e["t"][n:], rows[:, 0]]; o = np.argsort(t, kind="stable")
        new = dict(t=rows[:, 0], src=rows[:, 1], dst=rows[:, 2], cred=rows[:, 3], cat=rows[:, 4], y=np.ones(len(rows)), camp=np.full(len(rows), cid), agent=np.asarray(agent), order=np.asarray(order), refused=np.zeros(len(rows), bool))
        self.ev = {k: np.r_[v[:n], np.r_[v[n:], new[k].astype(v.dtype)][o]] for k, v in e.items()}
        self._grow(len(rows)); self.info["t1"] = max(self.info["t1"], int(rows[:, 0].max()) + 60); self.st = self._stream(); self.model.replace_tail(self.st, n)
        rec = dict(agents=0, each=0, share=None) | rec | dict(id=cid, starts_at=float(rows[:, 0].min()), ends_at=float(rows[:, 0].max()), caught_case=None, caught_at=None, caught_hops=None, response=None, never=0)
        self.attacks.append(rec); return rec
