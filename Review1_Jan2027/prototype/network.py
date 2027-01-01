"""Your own networks: learn what is normal from an imported log, then keep watching new logins. Everything is stored in prototype/workspace.

Learning means: fill the memory and set the yardstick (calibration) from the first 60% of the log. No labels are used and no
weight of the model changes. New machine and account names are fine, because the model keeps no weights per name.
"""
import glob, json, os, re, secrets, shutil, time
import numpy as np
import torch
from engine import HERE, TIERS
from trail.calibrate import discount_all
from trail.stream import Stream
from trail.swarm import SwarmWatch, fisher
from trail.tgn import Trail

HOME = os.environ.get("TRAIL_HOME", os.path.join(HERE, "workspace"))
DEMO = os.environ.get("TRAIL_SCENARIOS", os.path.join(HERE, "data"))
LEARN, MIN, SPARE = 0.6, 500, 3000                                # share used for learning, fewest logins, free places for new names


def save(path, obj):
    """Write to a side file first, so a power cut cannot leave half a file."""
    with open(path + ".new", "w", encoding="utf8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(path + ".new", path)


def read(path, default):
    try:
        with open(path, encoding="utf8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


class Settings:
    def __init__(self):
        os.makedirs(HOME, exist_ok=True); self.path = os.path.join(HOME, "settings.json")
        self.v = dict(token=secrets.token_urlsafe(24), webhook="", names="", live="") | read(self.path, {})
        self.write()

    def write(self, **kw):
        self.v.update(kw); save(self.path, self.v)

    def __getitem__(self, k):
        return self.v[k]


def folder(sid):
    sid = os.path.basename(sid)
    for base in (HOME, DEMO):
        if os.path.exists(os.path.join(base, sid, "info.json")):
            return os.path.join(base, sid)
    return None


def listing():
    out = []
    for f in sorted(glob.glob(os.path.join(HOME, "*", "info.json")), key=os.path.getmtime, reverse=True) + sorted(glob.glob(os.path.join(DEMO, "*", "info.json"))):
        i = read(f, None)
        if i: out.append({k: i.get(k) for k in ("id", "name", "dataset", "blurb", "events", "t0", "t1", "has_truth", "can_inject", "own", "epoch0", "report", "learned")})
    return out


def manner(auth, logon, ok):
    auth = {"KERBEROS": "Kerberos", "NEGOTIATE": "Negotiate", "NTLM": "NTLM"}.get(auth.upper(), "NTLM" if auth.upper().startswith("NTLM") else auth)
    return f"{auth} / {logon}" + ("" if ok else " (failed)")


def build(rows, name, report, progress=lambda share, text: None):
    """rows: logins sorted by time (see sources.py). Creates a new network folder and returns its id."""
    base = os.path.join(DEMO, "lanl-quiet")
    if not os.path.exists(os.path.join(base, "model.pt")):
        raise ValueError("The trained model is missing from prototype/data.")
    t = np.array([r[0] for r in rows]); real = t[0] > 1e8          # real dates, or seconds counted from the start of the log
    epoch0 = float(np.floor(t[0])); t = np.floor(t) - epoch0
    names = read(os.path.join(base, "names.json"), {})["manner"]; code = {m.lower(): k for k, m in enumerate(names)}
    cat = np.array([code.get(manner(*r[4:7]).lower(), len(names) - 1) for r in rows])
    def ids(*cols):
        seen = list(dict.fromkeys(x for c in zip(*cols) for x in c)); at = {n: k for k, n in enumerate(seen)}
        return seen + [""] * SPARE, [np.array([at[x] for x in c]) for c in cols]
    hosts, (s, d) = ids([r[2] for r in rows], [r[3] for r in rows]); creds, (u,) = ids([r[1] for r in rows])
    ck = torch.load(os.path.join(base, "model.pt"), map_location="cpu", weights_only=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    st = Stream(t, s, d, u, cat[:, None], len(hosts), len(creds), ck["cat_sizes"])
    m = Trail(len(hosts), len(creds), ck["cat_sizes"], seed=ck.get("seed", 0), **ck["kw"]); m.load_state_dict(ck["state"], strict=False); m.to(dev).attach(st, dev).eval()
    i0, warm = int(len(t) * LEARN), int(len(t) * .2)
    while i0 < len(t) - 1 and t[i0] == t[i0 - 1]:
        i0 += 1
    block = int(np.clip(i0 // 400, 64, 2048))                      # logins per memory update; the engine uses the same number later
    z, gs, gu, mach, tick = [], [], [], np.array(["$@" in c or c.endswith("$") for c in creds]).astype(int), time.time()
    with torch.no_grad():
        for i, j in st.batches(0, i0, block):
            z.append(m.surprise(*m(i, j)).float().cpu().numpy())
            tier = lambda c, x: np.digitize(c[torch.as_tensor(x[i:j], device=dev)].cpu().numpy(), TIERS) * 2 + mach[u[i:j]]
            gs.append(tier(m.out_h, s)); gu.append(tier(m.n_u, u)); m.observe(i, j)
            if time.time() - tick > .25:
                tick = time.time(); progress(j / i0, f"Learning what is normal: {j:,} of {i0:,} logins")
    z, gs, gu, cal = np.concatenate(z)[warm:], np.concatenate(gs)[warm:], np.concatenate(gu)[warm:], {}
    for v in range(z.shape[1]):
        g = gu if v == 0 else gs
        for k in ["all", *np.unique(g).tolist()]:
            r = np.sort(z[:, v] if k == "all" else z[g == k, v]); n = len(r)
            if k == "all" or n >= 1000:
                cal[f"cal_q_{v}_{k}"] = r; cal[f"cal_c_{v}_{k}"] = np.r_[n, n - np.searchsorted(r, r[1:], side="left")]
    pv = np.ones(z.shape)                                           # the learning part, judged with its own yardstick: what ordinary hours look like to the swarm watch
    for v in range(z.shape[1]):
        g = gu if v == 0 else gs
        for k in np.unique(g):
            r = cal.get(f"cal_q_{v}_{k}", cal[f"cal_q_{v}_all"]); w = g == k; pv[w, v] = (1 + len(r) - np.searchsorted(r, z[w, v], side="left")) / (1 + len(r))
    tri, cnt = np.unique(np.stack([u[:i0], s[:i0], d[:i0]], 1).astype(np.int64), axis=0, return_counts=True)
    span = max(t[i0 - 1] - t[0], 3600.0); per_day = max(i0 / span * 86400, 1.0)
    info = read(os.path.join(base, "info.json"), {}); addresses = report.pop("names", {})
    pv, _ = discount_all(pv, t[warm:i0], s[warm:i0], u[warm:i0], len(hosts), len(creds), info["repeat"], info["prior"]); w = SwarmWatch(per_day, len(hosts), len(creds), least=np.inf); w.push(0, t[warm:i0], s[warm:i0], u[warm:i0], fisher(pv))
    sid = "net-" + (re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "log") + "-" + secrets.token_hex(2)
    f = os.path.join(HOME, sid); tmp = f + ".part"; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
    np.savez_compressed(os.path.join(tmp, "events.npz"), t=t[i0:].astype(np.int64), src=s[i0:], dst=d[i0:], cred=u[i0:], cat=cat[i0:], y=np.zeros(len(t) - i0, np.int8), prev=np.c_[tri, cnt], **cal)
    np.savez_compressed(os.path.join(tmp, "swarm.npz"), h0=w.h0, logins=w.logins, peaks=w.peaks, per_day=per_day)
    save(os.path.join(tmp, "names.json"), dict(hosts=hosts, creds=creds, manner=names))
    torch.save(ck, os.path.join(tmp, "model.pt")); torch.save(m.snapshot(), os.path.join(tmp, "snapshot.pt"))
    save(os.path.join(tmp, "info.json"), dict(id=sid, name=name, own=True, dataset="Your log", blurb=f"{i0:,} logins used to learn what is normal, {len(t) - i0:,} checked.", events=int(len(t) - i0), learned=int(i0), t0=int(t[i0]) - 1, t1=int(t[-1]),
         epoch0=epoch0 if real else None, offset=epoch0, has_truth=False, can_inject=True, events_per_day=int(per_day), per_day=20, flow=info["flow"], repeat=info["repeat"], prior=info["prior"], trained_on=info["trained_on"], speed=600, block=block, report=report, addresses=addresses))
    os.rename(tmp, f)
    return sid


# ---------- what the analyst did, and logins that arrived later ----------
def journal(sid):
    return os.path.join(HOME, os.path.basename(sid), "live.jsonl")


def add_live(sid, rows):
    with open(journal(sid), "a", encoding="utf8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def live_rows(sid):
    """Stored live logins on the clock of this network."""
    off = read(os.path.join(HOME, sid, "info.json"), {}).get("offset", 0); out = []
    try:
        with open(journal(sid), encoding="utf8") as f:
            for line in f:
                try:
                    r = json.loads(line); out.append((r[0] - off, r[1], r[2], r[3], manner(*r[4:7])))
                except (ValueError, IndexError):
                    continue                                       # a half-written last line after a power cut
    except FileNotFoundError:
        pass
    return out


def keep(e):
    """Save decisions of an own network. Demo networks always start clean."""
    if e.own:
        save(os.path.join(e.dir, "decisions.json"), dict(notes={k: n for k, n in e.notes.items()}, ignore=e.ignore, per_day=e.per_day))


def recall(e):
    if e.own:
        d = read(os.path.join(e.dir, "decisions.json"), {})
        e.notes, e.ignore, e.per_day = d.get("notes", {}), d.get("ignore", []), d.get("per_day", e.per_day)
        e.flow = e._new_flow()
