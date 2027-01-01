"""Case book: groups alarms into cases an analyst can read, and keeps following an open case.

* An alarm joins a case from the last 24 hours if its source host or credential already raised an alarm there,
  or if its trail shares a step with it. Otherwise it opens a new case.
* After a case opens, a later surprising login is added to it when BOTH its credential and its source machine are
  already in the case. This recovers the hops that come after the alarm, when the evidence has been reset.
"""
DAY, FOLLOW = 86400, 20.0


class CaseBook:
    def __init__(self, gap=DAY, follow=FOLLOW):
        self.gap, self.level, self.cases = gap, follow, []
        self.src, self.cred, self.step, self.member = {}, {}, {}, {}

    def _live(self, c, t):
        return c if c is not None and t - c["updated"] <= self.gap else None

    def _add(self, c, i, t, rows):
        for k, s, d, u in rows:
            c["steps"].add(k); c["hosts"] |= {s, d}; c["creds"].add(u); self.step[k] = c; self.member[u] = c
        c["updated"] = t
        return c

    def alarm(self, i, t, rows):
        """rows: [(event, source, destination, credential)] of the traced trail, oldest first, ending with the alarm itself."""
        _, s, _, u = rows[-1]
        c = next((c for c in (self._live(x, t) for x in [self.src.get(s), self.cred.get(u), *[self.step.get(r[0]) for r in rows]]) if c), None)
        if c is None:
            c = dict(first=i, opened=t, updated=t, alarms=0, steps=set(), hosts=set(), creds=set()); self.cases.append(c)
        c["alarms"] += 1; self.src[s] = self.cred[u] = c
        return self._add(c, i, t, rows)

    def follow(self, i, t, s, d, u):
        c = self._live(self.member.get(u), t)
        return self._add(c, i, t, [(i, s, d, u)]) if c is not None and s in c["hosts"] else None


def build(t, src, dst, cred, surprise, alarm, parent, trace, follow=FOLLOW):
    """Offline version: one pass over a finished run."""
    import numpy as np
    book, row = CaseBook(follow=follow), lambda k: (int(k), int(src[k]), int(dst[k]), int(cred[k]))
    for i in np.flatnonzero(alarm | (surprise >= follow)):
        if alarm[i]:
            book.alarm(int(i), float(t[i]), [row(k) for k in trace(i, parent)])
        else:
            book.follow(int(i), float(t[i]), *row(i)[1:])
    return book.cases
