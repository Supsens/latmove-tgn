"""TRAIL Console server. Opens only on this computer and needs no internet.

With --lan, other computers may send logins to /api/ingest with the secret token, and can do nothing else.
"""
import argparse, asyncio, csv, hmac, html, io, json, os, shutil, socket, sys, tempfile, threading, time, urllib.request
from collections import deque
from contextlib import asynccontextmanager
from urllib.parse import urlsplit
import numpy as np
import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import network as net
import sources
from engine import HERE, STRATEGIES, Engine
from swarms import SWARMS

RESULTS = os.path.join(HERE, "..", "results", "console.json")
app = FastAPI(title="TRAIL Console", docs_url=None, redoc_url=None, openapi_url=None)
TICK, MAX_FILE, LAN, PORT = 0.2, 400_000_000, False, 8070
LOOPBACK = ("127.0.0.1", "::1")
FORMULA = ("=", "+", "-", "@", "\t", "\r")


class Hub:
    """eng is the network on screen. live is the network that receives new logins; it keeps running while another one is on screen."""

    def __init__(self):
        self.eng, self.id, self.playing, self.rush, self.speed, self.rate = None, None, False, False, 600.0, 0.0
        self.live, self.live_id, self.seen, self.last, self.received, self.waiting, self.addr = None, None, deque(maxlen=50000), None, 0, None, {}
        self.lock, self.clients, self.loop, self.job, self.set = threading.RLock(), set(), None, None, net.Settings()
        self.slow = None                                             # (log time, speed): back to this speed when the drill is over

    def send(self, kind, data):
        """Can be called from any thread."""
        msg = f"event: {kind}\ndata: {json.dumps(data)}\n\n"
        def put():
            for q in list(self.clients):
                if q.qsize() < 200:
                    q.put_nowait(msg)
        if self.loop:
            self.loop.call_soon_threadsafe(put)

    def open(self, sid):
        f = net.folder(sid)
        if f is None:
            raise HTTPException(404, "This network does not exist.")
        e = Engine(f)
        if e.own:
            net.recall(e); rows = net.live_rows(sid)
            if rows: e.append(rows)
        return e

    def load(self, sid, fresh=False):
        """Show a network. Own networks are checked to the end at once; demo networks wait for Play."""
        self.playing, self.slow = False, None
        with self.lock:
            self.eng = self.live if sid == self.live_id and self.live is not None and not fresh else self.open(sid)
            self.id, self.speed = sid, float(self.eng.info.get("speed", 600))
            if sid == self.live_id: self.live = self.eng
            self.rush = self.playing = self.eng.own and self.eng.done < len(self.eng.ev["t"])

    def wake(self):
        """After a restart, continue the live network."""
        sid = self.set["live"]
        if sid and net.folder(sid):
            with self.lock:
                self.live_id, self.live = sid, self.open(sid); self.live.step(self.live.info["t1"])

    def progress(self, share, text):
        self.job = dict(share=round(float(share), 3), text=text); self.send("job", self.job)


hub = Hub()


@app.middleware("http")
async def guard(q: Request, go):
    """Only this computer may use the console. A web page in the browser cannot call it either."""
    far = q.client is None or q.client.host not in LOOPBACK
    name = (urlsplit("//" + q.headers.get("host", "")).hostname or "").lower()
    if far and not (LAN and q.url.path == "/api/ingest" and q.method == "POST"):
        return JSONResponse(dict(detail="Only the computer that runs TRAIL can open it."), 403)
    if not far and name not in ("127.0.0.1", "localhost", "::1"):
        return JSONResponse(dict(detail="Open TRAIL as http://127.0.0.1."), 403)
    o = q.headers.get("origin")
    if o and q.method != "GET" and urlsplit(o).netloc != q.headers.get("host"):
        return JSONResponse(dict(detail="Requests from other web pages are not allowed."), 403)
    r = await go(q)
    r.headers["X-Content-Type-Options"] = "nosniff"; r.headers["X-Frame-Options"] = "DENY"; r.headers["Referrer-Policy"] = "no-referrer"
    r.headers.setdefault("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
    if q.url.path.startswith("/static") or q.url.path == "/": r.headers["Cache-Control"] = "no-cache"
    return r


def need():
    if hub.eng is None:
        raise HTTPException(409, "Open a network first.")
    return hub.eng


def counts():
    e = hub.eng
    return dict(events=e.done, surprising=e.surprising, alarms=e.alarms, cases=len(e.listed())) if e else dict(events=0, surprising=0, alarms=0, cases=0)


def live():
    """Where new logins go, and how long ago the last one came."""
    w = 0
    if hub.live_id is None:
        if hub.waiting is None: hub.waiting = len(inbox())
        w = hub.waiting
    return dict(network=hub.live_id, last=hub.last, received=hub.received, waiting=w, minimum=net.MIN)


def state():
    e = hub.eng
    base = dict(network=None, playing=False, rush=False, speed=hub.speed, clock=0, t0=0, t1=0, processed=0, total=0, events_per_second=0, per_day=20, threshold=0, cases=[], counts=counts(), injected=[], review=[], swarm=None, ignore=[], live=live(), job=hub.job)
    if e is None:
        return base
    i = {k: e.info.get(k) for k in ("id", "name", "dataset", "blurb", "has_truth", "can_inject", "own", "epoch0", "report", "learned")}
    return base | dict(network=i, playing=hub.playing, rush=hub.rush, clock=e.clock, t0=e.info["t0"], t1=e.info["t1"], processed=e.done, total=len(e.ev["t"]), events_per_second=round(hub.rate), per_day=e.per_day, threshold=e.threshold,
                       cases=[e.summary(c) for c in sorted(e.listed(), key=lambda c: (not c.get("swarm"), -c["evidence"]))[:300]], injected=e.drills(), review=e.review(), swarm=e.gauge(), ignore=e.ignore)


def push():
    with hub.lock:
        s = state()
    hub.send("state", s); return s


def advance():
    """One tick of replay; runs in a worker thread so the page stays responsive."""
    with hub.lock:
        e = hub.eng
        if e is None or not hub.playing:
            return None
        t = time.perf_counter(); e.touched = {}
        if hub.rush:                                                 # check everything quickly: the next 20,000 logins
            until = float(e.ev["t"][min(e.done + 20000, len(e.ev["t"]) - 1)]); until = e.info["t1"] if e.done + 20000 >= len(e.ev["t"]) else until
        else:
            until = min(e.clock + hub.speed * TICK, e.info["t1"])
        before = sum(a["caught_case"] is not None for a in e.attacks); new = e.step(until)
        hub.rate = 0.8 * hub.rate + 0.2 * len(new) / max(time.perf_counter() - t, 1e-6)
        pick = new[np.argsort(-e.A[new], kind="stable")][:34] if len(new) else new
        if len(new) > 34:
            pick = np.r_[pick, np.random.default_rng(len(new)).choice(new, 6, replace=False)]
        planted = new[e.ev["camp"][new] >= 0]                        # a launched attack is always shown, caught or not
        if len(planted):
            pick = np.r_[planted[:20], pick][:40]
        r = tick(e, pick)
        back = hub.slow and e.clock > hub.slow[0]
        if back: hub.speed, hub.slow = hub.slow[1], None
        if e.clock >= e.info["t1"] or not hub.rush and sum(a["caught_case"] is not None for a in e.attacks) > before:      # a drill waits for a decision when it is caught
            hub.playing = hub.rush = False
        return r, [e.case(c) for c in e.touched if c not in [q["id"] for q in e.cases if e.twin(q)]][:20], hub.playing and not back


def tick(e, pick):
    W = e.flow.host_evidence(e.clock); top = np.argsort(-W)[:40]
    return dict(clock=e.clock, t1=e.info["t1"], processed=e.done, total=len(e.ev["t"]), events_per_second=round(hub.rate), events=[e.event(i) for i in sorted(set(int(x) for x in pick))],
                hosts={e.hosts[h]: float(W[h]) for h in top if W[h] > 1}, counts=counts(), review=e.review(), swarm=e.gauge(), injected=e.drills())


async def loop():
    while True:
        t = time.perf_counter()
        try:
            r = await asyncio.to_thread(advance) if hub.playing else None
            if r:
                hub.send("tick", r[0])
                for c in r[1]:
                    hub.send("case", c)
                if r[1] or not r[2]:
                    await asyncio.to_thread(push)
        except Exception as ex:                                     # a bad event must not stop the console
            hub.playing = hub.rush = False; print("replay stopped:", repr(ex), flush=True); hub.send("problem", dict(text=f"Checking stopped: {ex}")); push()
        await asyncio.sleep(max(0.02, TICK - (time.perf_counter() - t)))


@asynccontextmanager
async def life(_):
    hub.loop = asyncio.get_running_loop()
    jobs = [asyncio.create_task(loop()), asyncio.create_task(asyncio.to_thread(hub.wake))]
    yield
    jobs[0].cancel()


app.router.lifespan_context = life


# ---------- networks ----------
class Load(BaseModel):
    network: str


@app.get("/api/networks")
def networks():
    return net.listing()


@app.post("/api/load")
def load(b: Load):
    hub.load(b.network); return push()


@app.delete("/api/networks/{sid}")
def remove(sid: str):
    f = os.path.join(net.HOME, os.path.basename(sid))
    if not sid.startswith("net-") or not os.path.isdir(f):
        raise HTTPException(404, "Only networks that you imported can be removed.")
    with hub.lock:
        if hub.id == sid: hub.eng = hub.id = None; hub.playing = hub.rush = False
        if hub.live_id == sid: hub.live = hub.live_id = None; hub.set.write(live="")
        shutil.rmtree(f)
    return push()


@app.post("/api/import")
async def import_logs(files: list[UploadFile] = File(...), name: str = Form("")):
    if hub.job:
        raise HTTPException(409, "Another import is running.")
    d = tempfile.mkdtemp(prefix="trail-")
    try:
        hub.progress(0, "Copying the file"); got, size = [], 0
        for k, f in enumerate(files[:200]):
            p = os.path.join(d, str(k)); got.append((p, os.path.basename(f.filename or "log")))
            with open(p, "wb") as o:
                while chunk := await f.read(1 << 20):
                    size += len(chunk)
                    if size > MAX_FILE: raise HTTPException(413, "The files are larger than 400 MB. Import a shorter period, or zip them.")
                    o.write(chunk)
        sid, rep = await asyncio.to_thread(learn, got, name.strip()[:80])
        await asyncio.to_thread(hub.load, sid); hub.job = None; hub.send("job", None)
        return dict(network=sid, report=rep, state=await asyncio.to_thread(push))
    except sources.LogError as x:
        raise HTTPException(422, str(x))
    except (ValueError, OSError) as x:
        raise HTTPException(422, f"This log could not be used: {x}")
    finally:
        hub.job = None; hub.send("job", None); shutil.rmtree(d, ignore_errors=True)


def learn(files, name):
    hub.progress(.02, "Reading the logins")
    rows, rep = sources.read_files(files, sources.host_names(hub.set["names"]), net.MIN)
    hub.progress(.3, f"Read {len(rows):,} logins. Learning what is normal")
    return net.build(rows, name or files[0][1].rsplit(".", 1)[0], rep, lambda s, t: hub.progress(.3 + .65 * s, t)), rep


# ---------- live logins ----------
def inbox(rows=None):
    """Logins that arrive before there is a network to check them."""
    p = os.path.join(net.HOME, "inbox.jsonl")
    if rows:
        with open(p, "a", encoding="utf8") as f:
            f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    try:
        with open(p, encoding="utf8") as f:
            return [tuple(json.loads(x)) for x in f if x.endswith("\n")]
    except FileNotFoundError:
        return []


@app.post("/api/ingest")
async def ingest(q: Request):
    """A list of login records (any format sources.py knows), as JSON or one JSON object per line."""
    key = q.headers.get("authorization", "").removeprefix("Bearer ").strip() or q.headers.get("x-trail-token", "")
    if not hmac.compare_digest(key.encode(), hub.set["token"].encode()):
        raise HTTPException(401, "The token is missing or wrong. Copy it from Data sources.")
    raw = bytearray()
    async for c in q.stream():
        raw += c
        if len(raw) > 20_000_000: raise HTTPException(413, "Send at most 20 MB at a time.")
    return await asyncio.to_thread(take, bytes(raw))


def take(raw):
    try:
        text = raw.decode("utf-8-sig").strip()
        try: d = json.loads(text) if text else []
        except json.JSONDecodeError: d = [json.loads(x) for x in text.splitlines() if x.strip()]
        d = d.get("events", [d]) if isinstance(d, dict) else d
        assert isinstance(d, list) and all(isinstance(r, dict) for r in d)
    except (ValueError, AssertionError):
        raise HTTPException(422, "Send a JSON list of logins, or one JSON object per line.")
    with hub.lock:
        rd = sources.Reader(sources.host_names(hub.set["names"]), (hub.live.info.get("addresses", {}) if hub.live else {}) | hub.addr)
        for r in d: rd.add(sources.unwrap(r))
        rows = rd.done(0); hub.addr = rd.name
        new = [r for r in rows if r not in hub.seen]; hub.seen.extend(new)      # a collector may send the same login twice
        if new:
            hub.last, hub.received = time.time(), hub.received + len(new)
            if hub.live_id is None:
                hub.waiting = len(inbox(new))
            else:
                net.add_live(hub.live_id, new); e = hub.live
                if e is not None:
                    off = e.info["offset"]; e.touched = {}; old = {c["id"] for c in e.listed()}
                    try:
                        e.append([(r[0] - off, r[1], r[2], r[3], net.manner(*r[4:7])) for r in new])
                    except ValueError as x:
                        hub.send("problem", dict(text=str(x))); return dict(received=len(d), used=0, error=str(x))
                    fresh = e.step(e.info["t1"]) if not (e is hub.eng and hub.playing) else np.array([], int)
                    opened = [e.summary(c) for c in e.listed() if c["id"] not in old]
                    if e is hub.eng and len(fresh):
                        hub.send("tick", tick(e, fresh[-40:]))
                        for c in list(e.touched)[:20]: hub.send("case", e.case(c))
                    for c in opened: hub.send("alert", c | dict(network=hub.live_id)); notify(c, e.info["name"])
    if new: push()
    return dict(received=len(d), used=len(new), skipped=dict(rd.skipped))


@app.post("/api/live/start")
async def live_start(b: Load):
    """Send new logins to this network. 'inbox' makes a network from the logins that arrived so far."""
    sid = b.network
    if sid == "inbox":
        rows = sorted(inbox())
        if len(rows) < net.MIN:
            raise HTTPException(422, f"{len(rows):,} logins have arrived. At least {net.MIN:,} are needed to learn what is normal.")
        rd = sources.Reader(); rd.rows, rd.seen = rows, len(rows); rows = rd.done(); rep = rd.report(rows) | dict(names=dict(hub.addr))
        try:
            sid = await asyncio.to_thread(net.build, rows, "My network", rep, lambda s, t: hub.progress(s, t))
        finally:
            hub.job = None; hub.send("job", None)
        os.replace(os.path.join(net.HOME, "inbox.jsonl"), os.path.join(net.HOME, sid, "first-logins.jsonl")); hub.waiting = 0
    elif not sid.startswith("net-") or net.folder(sid) is None:
        raise HTTPException(422, "Choose a network that you imported.")
    elif net.read(os.path.join(net.folder(sid), "info.json"), {}).get("epoch0") is None:
        raise HTTPException(422, "This log has no real dates, so new logins cannot be added to it.")
    with hub.lock:
        hub.live_id, hub.live = sid, hub.eng if hub.id == sid else None; hub.set.write(live=sid)
    await asyncio.to_thread(hub.load, sid); return await asyncio.to_thread(push)


@app.post("/api/live/stop")
def live_stop():
    with hub.lock:
        hub.live = hub.live_id = hub.waiting = None; hub.set.write(live="")
    return push()


def notify(c, name, wait=False):
    """Posts a short message to the address the user typed in Settings (Slack, Teams and Discord accept this form)."""
    url = hub.set["webhook"]
    if not url:
        return None
    text = f"TRAIL: {c['title']} ({c['times']:.1f}x {'the record of similar hours' if c.get('swarm') else 'the alert line'}, {c['steps']} logins) in {name}."
    def go():
        try:
            r = urllib.request.Request(url, json.dumps(dict(text=text, content=text)).encode(), {"Content-Type": "application/json", "User-Agent": "TRAIL"})
            with urllib.request.urlopen(r, timeout=8) as a: return f"Sent (answer {a.status})."
        except Exception as x:
            print("webhook failed:", x, flush=True); hub.send("problem", dict(text=f"The alert message could not be sent: {x}")); return None
    if wait: return go()
    threading.Thread(target=go, daemon=True).start()


# ---------- replay and drills ----------
class Control(BaseModel):
    action: str = Field(pattern="^(play|pause|reset|finish|speed)$")
    speed: float | None = Field(None, ge=1, le=20000)


class Budget(BaseModel):
    per_day: int = Field(ge=1, le=1000)


class Inject(BaseModel):
    strategy: str
    hops: int = Field(4, ge=2, le=8)
    gap: int = Field(120, ge=5, le=14400)
    start: str | None = None
    share: str = "message_board"
    agents: int = Field(24, ge=4, le=60)
    each: int = Field(2, ge=1, le=3)
    minutes: int = Field(10, ge=2, le=720)


@app.get("/api/state")
def get_state():
    with hub.lock:
        return state()


@app.post("/api/control")
def control(b: Control):
    e = need()
    if b.speed: hub.speed = b.speed
    if b.action in ("play", "finish"):
        hub.rush = b.action == "finish"; hub.playing = e.clock < e.info["t1"]
    elif b.action == "pause":
        hub.playing = hub.rush = False
    elif b.action == "reset":
        hub.playing = hub.rush = False
        if e.own: hub.load(hub.id, fresh=True); hub.playing = hub.rush = False
        else:
            with hub.lock: e.info["t1"] = int(e.base["t"][-1]) if e.attacks else e.info["t1"]; e.reset()
    return push()


@app.post("/api/budget")
def budget(b: Budget):
    with hub.lock:
        e = need(); e.set_budget(b.per_day); net.keep(e)
    return push()


@app.get("/api/strategies")
def strategies():
    return dict(one=[dict(id=k, name=k.replace("_", " ").capitalize(), blurb=v) for k, v in STRATEGIES.items()], swarm=[dict(id=k, name=n, blurb=t) for k, (n, t) in SWARMS.items()])


@app.post("/api/inject")
def inject(b: Inject):
    with hub.lock:
        e = need()
        if not e.info["can_inject"]:
            raise HTTPException(409, "Attacks can be launched only in login networks.")
        try:
            r = e.inject_swarm(b.share, b.agents, b.each, b.minutes) if b.strategy == "swarm" else e.inject(b.strategy, b.hops, b.gap, b.start or None)
        except (ValueError, IndexError) as x:
            raise HTTPException(422, f"This network has no room for that attack ({x}). Try another kind or a smaller one.")
        hub.playing, hub.rush = True, False
        hub.slow = (r["ends_at"], hub.slow[1] if hub.slow else hub.speed); hub.speed = max((r["ends_at"] - r["starts_at"]) / 20, 1)      # show the whole drill in about 20 seconds
    push(); return dict(path=r["path"], credential=r["credential"], starts_at=r["starts_at"], ends_at=r["ends_at"], logins=r["hops"])


# ---------- cases and machines ----------
class Verdict(BaseModel):
    verdict: str = Field(pattern="^(open|progress|confirmed|dismissed)$")
    note: str = Field("", max_length=4000)


class Rule(BaseModel):
    account: str = Field(max_length=300)
    machine: str = Field(max_length=300)
    remove: bool = False


def one(cid):
    c = need().case(cid)
    if c is None:
        raise HTTPException(404, "This case no longer exists. The alert line may have changed.")
    return c


@app.get("/api/case/{cid}")
def get_case(cid: str):
    with hub.lock:
        return one(cid)


@app.post("/api/case/{cid}")
def set_case(cid: str, b: Verdict):
    with hub.lock:
        one(cid); e = need(); e.set_note(cid, b.verdict, b.note, time.time()); net.keep(e); c = e.case(cid)
    push(); return c


class Response_(BaseModel):
    lock: bool = True
    isolate: bool = False
    check: bool = True
    delay: int = Field(0, ge=0, le=3600)


@app.post("/api/case/{cid}/respond")
def respond(cid: str, b: Response_):
    """Plays out a response in a drill, and lets the replay go on. A real network is never changed."""
    with hub.lock:
        one(cid); e = need()
        try: e.respond(cid, b.lock, b.isolate, b.check, b.delay)
        except ValueError as x: raise HTTPException(409, str(x))
        c = e.case(cid); hub.playing, hub.rush = e.clock < e.info["t1"], False
    push(); return c


@app.post("/api/ignore")
def ignore(b: Rule):
    with hub.lock:
        e = need(); r = dict(account=b.account, machine=b.machine)
        rules = [x for x in e.ignore if x != r] + ([] if b.remove else [r])
        if not b.remove and (b.account not in e.cid or b.machine not in e.hid):
            raise HTTPException(422, "This account or machine is not in the network.")
        e.set_ignore(rules[-500:]); net.keep(e)
    return push()


@app.get("/api/recent")
def recent():
    """The latest different logins, for the map when nothing is being replayed."""
    with hub.lock:
        e = need(); lo = max(0, e.done - 3000); k = np.arange(lo, e.done)
        _, at = np.unique(np.stack([e.ev["src"][k], e.ev["dst"][k]]), axis=1, return_index=True)
        return tick(e, k[np.sort(at)][-60:])


@app.get("/api/timeline")
def timeline():
    with hub.lock:
        return need().timeline()


@app.get("/api/machines")
def machines(q: str = ""):
    with hub.lock:
        return need().machines(q[:200])


@app.get("/api/machine")
def machine(name: str):
    with hub.lock:
        e = need()
        if name not in e.hid:
            raise HTTPException(404, "This machine is not in the network.")
        return e.host(name)


# ---------- reports ----------
WORD = dict(open="New", progress="In progress", confirmed="Confirmed attack", dismissed="False alarm")


def stamp(e, t):
    z = e.info.get("epoch0")
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(z + t)) if z is not None else f"Day {int(t // 86400) + 1} {time.strftime('%H:%M:%S', time.gmtime(t % 86400))}"


@app.get("/api/case/{cid}/report")
def report(cid: str):
    """A page that stands alone: print it or save it as PDF."""
    with hub.lock:
        c = one(cid); e = need(); x = lambda v: html.escape(str(v))
        rows = "".join(f"<tr><td>{n}</td><td>{x(stamp(e, s['t']))}</td><td>{x(s['cred'])}</td><td>{x(s['src'])}</td><td>{x(s['dst'])}</td><td>{x(s['kind'])}{'' if s['ok'] else ' (failed)'}</td><td>{x(s['reason'])}</td></tr>" for n, s in enumerate(c["path"], 1))
        page = f"""<!doctype html><html lang="en"><meta charset="utf-8"><title>Case report: {x(c['title'])}</title><style>body{{font:14px/1.5 "Segoe UI",sans-serif;color:#17202a;max-width:1000px;margin:32px auto;padding:0 24px}}h1{{font-size:24px;margin:0 0 4px}}h2{{font-size:16px;margin:28px 0 8px}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #d5dbe1;padding:7px 8px;text-align:left;vertical-align:top;overflow-wrap:break-word}}th{{font-size:12px;color:#556}}.m{{color:#556}}@media print{{body{{margin:0}}tr{{break-inside:avoid}}}}</style>
<h1>{x(c['title'])}</h1><p class="m">{x(e.info['name'])}{' (attack drill, not real activity)' if c['drill'] else ''}. First login {x(stamp(e, c['first']))}, case opened {x(stamp(e, c['opened']))}, last login {x(stamp(e, c['updated']))}. Status: {WORD[c['verdict']]}.</p>
<h2>Why this is suspicious</h2><ul>{''.join(f'<li>{x(w)}</li>' for w in c['why'])}</ul><h2>{'The logins' if c['swarm'] else 'The trail'}</h2><table><tr><th>#</th><th>Time</th><th>Account</th><th>From</th><th>To</th><th>How</th><th>What was unusual</th></tr>{rows}</table>
{f"<p class='m'>The first 60 of {c['steps']} logins are listed.</p>" if c['steps'] > 60 else ''}<h2>Suggested next steps</h2><ol>{''.join(f'<li>{x(w)}</li>' for w in c['todo'])}</ol><h2>Analyst notes</h2><p>{x(c['note']).replace(chr(10), '<br>') or 'None.'}</p>
<p class="m">Made by TRAIL on {time.strftime('%Y-%m-%d %H:%M')}. TRAIL points to unusual linked logins. A person must decide whether they are an attack.</p></html>"""
    return Response(page, media_type="text/html; charset=utf-8", headers={"Content-Disposition": f'inline; filename="{cid}.html"'})


def table(name, head, rows):
    f = io.StringIO(); w = csv.writer(f); w.writerow(head)
    w.writerows([("'" + v if isinstance(v, str) and v.startswith(FORMULA) else v) for v in r] for r in rows)      # a name must not become a spreadsheet formula
    return Response("\ufeff" + f.getvalue(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@app.get("/api/case/{cid}/csv")
def case_csv(cid: str):
    with hub.lock:
        c = one(cid); e = need()
        return table(cid, ["time", "account", "source", "destination", "how", "success", "what was unusual"], [[stamp(e, s["t"]), s["cred"], s["src"], s["dst"], s["kind"], s["ok"], s["reason"]] for s in c["path"]])


@app.get("/api/cases.csv")
def cases_csv():
    with hub.lock:
        e = need()
        return table("cases", ["case", "status", "title", "first login", "opened", "last login", "times the alert line", "logins", "machines", "drill", "note"],
                     [[c["id"], WORD[c["verdict"]], c["title"], stamp(e, c["first"]), stamp(e, c["opened"]), stamp(e, c["updated"]), round(c["times"], 2), c["steps"], c["hosts"], c["drill"], e.note(r).get("note", "")] for r in e.listed() for c in [e.summary(r)]])


# ---------- settings and reference pages ----------
class Prefs(BaseModel):
    webhook: str | None = Field(None, max_length=1000)
    names: str | None = Field(None, max_length=500_000)
    test: bool = False


@app.get("/api/settings")
def settings():
    return {k: hub.set[k] for k in ("token", "webhook", "names")} | dict(port=PORT, lan=LAN, folder=net.HOME, collector=os.path.join(HERE, "collector", "trail-collector.ps1"))


@app.post("/api/settings")
def set_settings(b: Prefs):
    if b.webhook is not None:
        u = urlsplit(b.webhook.strip())
        if b.webhook.strip() and not (u.scheme == "https" or (u.scheme == "http" and u.hostname in ("127.0.0.1", "localhost"))):
            raise HTTPException(422, "The address must start with https://.")
        hub.set.write(webhook=b.webhook.strip())
    if b.names is not None: hub.set.write(names=b.names)
    if b.test:
        r = notify(dict(title="Test message. Alerts will look like this", times=1.0, steps=0), "TRAIL", wait=True)
        if r is None: raise HTTPException(422, "The message could not be sent. Check the address.")
        return settings() | dict(message=r)
    return settings()


@app.get("/api/results")
def results():
    return json.load(open(RESULTS, encoding="utf8")) if os.path.exists(RESULTS) else dict(sections=[])


@app.get("/api/model")
def model():
    e = hub.eng or hub.live
    return dict(name="TRAIL", parameters=e.params if e else 176091, device=("GPU" if e and e.device.startswith("cuda") else "CPU") if e else "", trained_on=e.info["trained_on"] if e else "", modules=json.load(open(os.path.join(HERE, "modules.json"), encoding="utf8")))


@app.get("/api/stream")
async def stream():
    q = asyncio.Queue(); hub.clients.add(q)

    async def gen():
        try:
            yield f"event: state\ndata: {json.dumps(await asyncio.to_thread(get_state))}\n\n"
            while True:
                try:
                    yield await asyncio.wait_for(q.get(), 15)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
        finally:
            hub.clients.discard(q)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@app.get("/")
def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"))


app.mount("/static", StaticFiles(directory=os.path.join(HERE, "static")), name="static")
app.mount("/examples", StaticFiles(directory=os.path.join(HERE, "examples")), name="examples")

if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("--port", type=int, default=8070); a.add_argument("--lan", action="store_true", help="let other computers send logins (token needed)"); a = a.parse_args()
    LAN, PORT = a.lan, a.port
    with socket.socket() as k:
        if k.connect_ex(("127.0.0.1", a.port)) == 0:
            sys.exit("TRAIL is already running. Close its other black window, then start it again.")
    print(f"TRAIL Console: http://127.0.0.1:{a.port}", flush=True)
    uvicorn.run(app, host="0.0.0.0" if a.lan else "127.0.0.1", port=a.port, log_level="warning")
