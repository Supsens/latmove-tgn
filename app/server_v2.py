"""V2 real-time SOC console backend.

Real public LANL data only: the engine replays the chronological *test* split
of the LANL slice (auth + netflow events, real red-team ground truth) through
the trained TGN and pushes scored events to the browser over a WebSocket at a
configurable wall-clock rate. The optional red-team drill injects a clearly
labelled synthetic pass-the-hash chain onto real hosts for path-reconstruction
demos — it is never mixed into metrics.

Run:  uvicorn app.server_v2:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import json
import time
from collections import deque
from pathlib import Path
import sys

import numpy as np
import torch
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.attack_sim.lateral import inject_lateral
from src.data.preprocess import OUT, load_slice
from src.detect.explain import explain_path
from src.detect.paths import reconstruct_path
from src.models.tgn import TGN

STATIC = Path(__file__).resolve().parent / "static_v2"
CKPT_V2 = ROOT / "checkpoints" / "tgn_v2.pt"
CKPT_V1 = ROOT / "checkpoints" / "tgn.pt"
METRICS_V2 = ROOT / "results" / "metrics_v2.csv"

ETYPE_NAMES = {0: "kerberos", 1: "ntlm", 2: "auth", 3: "netflow"}

app = FastAPI(title="latmove-tgn v2 — real-time temporal graph IDS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Engine:
    """Scores one event at a time and maintains rolling console state."""

    def __init__(self) -> None:
        self.data = load_slice()
        self.names = np.asarray(self.data["names"], dtype=object)
        self.name_to_id = {str(n): i for i, n in enumerate(self.names)}
        self.etype = self.data.get("etype")
        n_nodes = int(self.names.shape[0])
        feat_dim = int(self.data["feat"].shape[1])
        self.model = TGN(n_nodes, feat_dim)
        self.threshold = 0.5
        self.warm_state: dict | None = None
        ckpt = CKPT_V2 if CKPT_V2.exists() else CKPT_V1
        if ckpt.exists():
            blob = torch.load(ckpt, map_location="cpu", weights_only=False)
            self.model.load_state_dict(blob["state"])
            self.threshold = float(blob.get("threshold", 0.5))
            # keep a copy of warm memory so reset() restores test-boundary state
            self.warm_state = {k: v.clone() for k, v in blob["state"].items()}
            self.ckpt_name = ckpt.name
        else:
            self.ckpt_name = None
        self.model.eval()
        self.test_idx = np.where(self.data["split"] == 2)[0]
        self.lock = asyncio.Lock()
        self.reset()

    # ------------------------------------------------------------- state
    def reset(self) -> None:
        if self.warm_state is not None:
            self.model.load_state_dict(self.warm_state)
        else:
            self.model.reset_state()
        self.pos = 0  # position inside test_idx
        self.injected: deque[dict] = deque()
        self.log: deque[dict] = deque(maxlen=1200)
        self.alert: dict | None = None
        self.alert_history: list[dict] = []
        self.stats = {
            "processed": 0,  # real LANL events only
            "alerts": 0,
            "redteam_seen": 0,
            "redteam_flagged": 0,
            "benign_flagged": 0,
            "risk_sum": 0.0,  # over real events only, so mean_risk stays honest
            "drill_events": 0,  # injected, counted separately and never mixed in
            "drill_flagged": 0,
            "started_wall": time.time(),
        }
        self.risk_series: deque[dict] = deque(maxlen=600)

    # ------------------------------------------------------------ scoring
    def _score_one(self, sid: int, did: int, t: float, feat: list[float]) -> float:
        s = torch.tensor([sid], dtype=torch.long)
        d = torch.tensor([did], dtype=torch.long)
        tt = torch.tensor([float(t)], dtype=torch.float32)
        f = torch.tensor([feat], dtype=torch.float32)
        with torch.no_grad():
            risk = float(self.model.score(s, d, tt, f)["risk"][0])
            self.model.observe(s, d, tt, f)
        return risk

    def step(self, n: int = 1) -> list[dict]:
        rows: list[dict] = []
        for _ in range(n):
            if self.injected:
                ev = self.injected.popleft()
                sid = self.name_to_id.get(ev["src"], 0)
                did = self.name_to_id.get(ev["dst"], 0)
                risk = self._score_one(sid, did, ev["t"], ev["feat"])
                row = {
                    "t": int(ev["t"]),
                    "src": ev["src"],
                    "dst": ev["dst"],
                    "risk": round(risk, 4),
                    "etype": "drill",
                    "label": 1,
                    "injected": True,
                }
            else:
                if self.pos >= len(self.test_idx):
                    return rows
                i = int(self.test_idx[self.pos])
                self.pos += 1
                risk = self._score_one(
                    int(self.data["src"][i]),
                    int(self.data["dst"][i]),
                    float(self.data["t"][i]),
                    self.data["feat"][i].tolist(),
                )
                et = int(self.etype[i]) if self.etype is not None else (0 if self.data["feat"][i][0] < 0.5 else 3)
                label = int(self.data["y"][i])
                row = {
                    "t": int(self.data["t"][i]),
                    "src": str(self.names[int(self.data["src"][i])]),
                    "dst": str(self.names[int(self.data["dst"][i])]),
                    "risk": round(risk, 4),
                    "etype": ETYPE_NAMES.get(et, "auth"),
                    "label": label,
                    "injected": False,
                }
            self.log.append(row)
            rows.append(row)
            st = self.stats
            hot = row["risk"] >= self.threshold
            # Injected drill events are synthetic. They must never touch the
            # detection counters, otherwise the console reports a red-team
            # detection rate that includes attacks we planted ourselves.
            if row["injected"]:
                st["drill_events"] += 1
                if hot:
                    st["drill_flagged"] += 1
            else:
                st["processed"] += 1
                st["risk_sum"] += row["risk"]
                if row["label"] == 1:
                    st["redteam_seen"] += 1
                if hot:
                    if row["label"] == 1:
                        st["redteam_flagged"] += 1
                    else:
                        st["benign_flagged"] += 1
            if hot:
                self._raise_alert(row)
            self.risk_series.append({"t": row["t"], "risk": row["risk"], "hot": hot, "label": row["label"]})
        return rows

    # A multi-hop chain is the analyst-relevant output; a lone hot edge is noise
    # by comparison. Without this, a 1-hop alert arriving a second later wipes a
    # 5-hop reconstruction off the screen before anyone can read it.
    ALERT_HOLD_SECONDS = 25.0

    def _supersedes_current(self, n_hops: int, drill: bool) -> bool:
        """Should a new alert replace the one currently on screen?"""
        cur = self.alert
        if cur is None:
            return True
        age = time.time() - cur.get("wall", 0.0)
        if age >= self.ALERT_HOLD_SECONDS:
            return True
        cur_hops = len(cur.get("hops", []))
        # richer chain always wins; a drill promotion beats an equal-length real one
        if n_hops > cur_hops:
            return True
        if n_hops == cur_hops and drill and not cur.get("drill"):
            return True
        return False

    def _raise_alert(self, seed_row: dict) -> None:
        log = list(self.log)
        src = np.array([self.name_to_id.get(r["src"], 0) for r in log])
        dst = np.array([self.name_to_id.get(r["dst"], 0) for r in log])
        t = np.array([r["t"] for r in log])
        risk = np.array([r["risk"] for r in log])
        path = reconstruct_path(
            src, dst, t, risk, self.names, self.threshold, seed_event=len(log) - 1, window=7200
        )
        drill = seed_row.get("injected", False) or any(r.get("injected") for r in log[-8:])

        if len(path["hops"]) < 2 and not drill:
            alert = {
                "kind": "edge",
                "drill": False,
                "threshold": self.threshold,
                "path": [seed_row["src"], seed_row["dst"]],
                "hops": [
                    {
                        "t": seed_row["t"],
                        "src": seed_row["src"],
                        "dst": seed_row["dst"],
                        "risk": seed_row["risk"],
                        "index": -1,
                    }
                ],
                "delay": 0,
                "explanation": (
                    f"Single high-risk edge {seed_row['src']} → {seed_row['dst']} "
                    f"(risk {seed_row['risk']:.2f} ≥ threshold {self.threshold:.2f}). "
                    "No time-consistent chain found in the recent window yet."
                ),
                "wall": time.time(),
            }
        else:
            alert = {
                "kind": "path",
                "drill": drill,
                "threshold": self.threshold,
                "path": path["nodes"],
                "hops": path["hops"],
                "delay": path["delay"],
                "explanation": explain_path(path["hops"], path["nodes"]),
                "wall": time.time(),
            }

        self.stats["alerts"] += 1
        # History is the audit trail: every alert lands here, even when the panel
        # keeps showing a richer chain.
        self._push_history(alert)
        if self._supersedes_current(len(alert["hops"]), alert["drill"]):
            self.alert = alert

    def _push_history(self, alert: dict) -> None:
        self.alert_history.append(
            {
                "wall": alert["wall"],
                "kind": alert["kind"],
                "drill": alert["drill"],
                "path": alert["path"][:8],
                "peak": max((x["risk"] for x in alert["hops"]), default=0.0),
                "hops": len(alert["hops"]),
            }
        )
        self.alert_history = self.alert_history[-40:]

    # ------------------------------------------------------------- drill
    def launch_drill(self) -> int:
        t_now = int(self.log[-1]["t"]) if self.log else int(self.data["t"][self.test_idx[min(self.pos, len(self.test_idx) - 1)]])
        for ev in inject_lateral(self.names, t_now):
            self.injected.append(ev)
        return len(self.injected)

    # ------------------------------------------------------------ payload
    def snapshot(self) -> dict:
        st = self.stats
        return {
            "processed": st["processed"],
            "total": int(len(self.test_idx)),
            "alerts": st["alerts"],
            "redteam_seen": st["redteam_seen"],
            "redteam_flagged": st["redteam_flagged"],
            "benign_flagged": st["benign_flagged"],
            "mean_risk": round(st["risk_sum"] / max(st["processed"], 1), 4),
            "threshold": round(self.threshold, 4),
            "drill_events": st["drill_events"],
            "drill_flagged": st["drill_flagged"],
        }


engine: Engine | None = None
replay = {"running": False, "eps": 8.0, "task": None}
clients: set[WebSocket] = set()


def get_engine() -> Engine:
    global engine
    if engine is None:
        engine = Engine()
    return engine


async def broadcast(msg: dict) -> None:
    dead = []
    data = json.dumps(msg)
    for ws in clients:
        try:
            await ws.send_text(data)
        except Exception:
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)


async def replay_loop() -> None:
    e = get_engine()
    batch_wall = 0.25  # push every 250 ms
    while replay["running"]:
        n = max(1, int(replay["eps"] * batch_wall))
        async with e.lock:
            rows = await asyncio.to_thread(e.step, n)
        if not rows:
            replay["running"] = False
            await broadcast({"type": "done", "stats": e.snapshot()})
            break
        await broadcast(
            {
                "type": "events",
                "events": rows,
                "stats": e.snapshot(),
                "alert": e.alert,
                "history": e.alert_history[-8:][::-1],
            }
        )
        await asyncio.sleep(batch_wall)


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/v2/meta")
def meta() -> dict:
    e = get_engine()
    meta_path = OUT / "meta.json"
    blob = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    metrics = METRICS_V2.read_text(encoding="utf-8") if METRICS_V2.exists() else ""
    return {
        "threshold": e.threshold,
        "n_nodes": int(e.names.shape[0]),
        "n_events": int(len(e.data["t"])),
        "n_test": int(len(e.test_idx)),
        "checkpoint": e.ckpt_name,
        "slice": blob,
        "metrics_v2": metrics,
        "replay": {"running": replay["running"], "eps": replay["eps"]},
    }


@app.post("/api/v2/start")
async def start(eps: float = 8.0) -> dict:
    replay["eps"] = float(max(0.5, min(eps, 400.0)))
    if not replay["running"]:
        replay["running"] = True
        replay["task"] = asyncio.create_task(replay_loop())
    return {"running": True, "eps": replay["eps"]}


@app.post("/api/v2/pause")
async def pause() -> dict:
    replay["running"] = False
    return {"running": False}


@app.post("/api/v2/speed")
async def speed(eps: float = 8.0) -> dict:
    replay["eps"] = float(max(0.5, min(eps, 400.0)))
    return {"eps": replay["eps"]}


@app.post("/api/v2/reset")
async def reset() -> dict:
    replay["running"] = False
    e = get_engine()
    async with e.lock:
        e.reset()
    await broadcast({"type": "reset", "stats": e.snapshot()})
    return {"ok": True}


@app.post("/api/v2/drill")
async def drill() -> dict:
    e = get_engine()
    async with e.lock:
        queued = e.launch_drill()
    if not replay["running"]:
        replay["running"] = True
        replay["task"] = asyncio.create_task(replay_loop())
    return {"queued": queued}


@app.get("/api/v2/state")
def state() -> dict:
    e = get_engine()
    return {
        "stats": e.snapshot(),
        "alert": e.alert,
        "history": e.alert_history[-8:][::-1],
        "recent": list(e.log)[-30:],
        "series": list(e.risk_series)[-240:],
    }


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    clients.add(ws)
    e = get_engine()
    try:
        await ws.send_text(
            json.dumps(
                {
                    "type": "hello",
                    "stats": e.snapshot(),
                    "alert": e.alert,
                    "history": e.alert_history[-8:][::-1],
                    "recent": list(e.log)[-30:],
                    "replay": {"running": replay["running"], "eps": replay["eps"]},
                }
            )
        )
        while True:
            raw = await ws.receive_text()
            try:
                cmd = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if cmd.get("op") == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(ws)


app.mount("/static", StaticFiles(directory=STATIC), name="static")


def main() -> None:
    import uvicorn

    uvicorn.run("app.server_v2:app", host="0.0.0.0", port=8000, reload=False)


if __name__ == "__main__":
    main()
