"""SOC console backend: replay LANL slice, score with TGN, inject lateral movement."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import torch
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.attack_sim.lateral import inject_lateral
from src.data.preprocess import OUT, load_slice
from src.detect.explain import explain_path
from src.detect.paths import reconstruct_path
from src.detect.score import choose_threshold
from src.models.tgn import TGN

STATIC = Path(__file__).resolve().parent / "static"
CKPT = ROOT / "checkpoints" / "tgn.pt"

app = FastAPI(title="Temporal graph IDS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class Engine:
    def __init__(self) -> None:
        self.data = load_slice()
        self.names = np.asarray(self.data["names"], dtype=object)
        n_nodes = int(self.names.shape[0])
        feat_dim = int(self.data["feat"].shape[1])
        self.model = TGN(n_nodes, feat_dim)
        if CKPT.exists():
            blob = torch.load(CKPT, map_location="cpu", weights_only=False)
            self.model.load_state_dict(blob["state"])
        self.model.eval()
        self.threshold = 0.55
        self._fit_threshold()
        self.reset()

    def _fit_threshold(self) -> None:
        split = self.data["split"]
        val = np.where(split == 1)[0]
        if len(val) == 0:
            return
        self.model.reset_state()
        scores = []
        ys = []
        batch = 128
        for i in range(0, len(val), batch):
            sl = val[i : i + batch]
            s, d, t, f = self._tensors(sl)
            with torch.no_grad():
                out = self.model.score(s, d, t, f)
                self.model.observe(s, d, t, f)
            scores.append(out["risk"].numpy())
            ys.append(self.data["y"][sl])
        self.threshold = choose_threshold(np.concatenate(ys), np.concatenate(scores), max_fpr=0.05)
        self.model.reset_state()

    def reset(self) -> None:
        self.model.reset_state()
        # start replay in the test region so alerts are possible
        test = np.where(self.data["split"] == 2)[0]
        self.cursor = int(test[0]) if len(test) else 0
        self.log: list[dict] = []
        self.alert: dict | None = None
        self.injected: list[dict] = []
        self.name_to_id = {str(n): i for i, n in enumerate(self.names)}

    def _tensors(self, sl):
        return (
            torch.as_tensor(self.data["src"][sl], dtype=torch.long),
            torch.as_tensor(self.data["dst"][sl], dtype=torch.long),
            torch.as_tensor(self.data["t"][sl], dtype=torch.float32),
            torch.as_tensor(self.data["feat"][sl], dtype=torch.float32),
        )

    def _score_one(self, src_id: int, dst_id: int, t: int, feat: list[float]) -> float:
        s = torch.tensor([src_id], dtype=torch.long)
        d = torch.tensor([dst_id], dtype=torch.long)
        tt = torch.tensor([float(t)], dtype=torch.float32)
        f = torch.tensor([feat], dtype=torch.float32)
        with torch.no_grad():
            risk = float(self.model.score(s, d, tt, f)["risk"][0])
            self.model.observe(s, d, tt, f)
        return risk

    def step(self, n: int = 40) -> list[dict]:
        rows = []
        n_events = len(self.data["t"])
        for _ in range(n):
            if self.injected:
                ev = self.injected.pop(0)
                sid = self.name_to_id[ev["src"]]
                did = self.name_to_id[ev["dst"]]
                risk = self._score_one(sid, did, ev["t"], ev["feat"])
                row = {
                    "t": ev["t"],
                    "src": ev["src"],
                    "dst": ev["dst"],
                    "risk": risk,
                    "injected": True,
                    "index": -1,
                }
            else:
                if self.cursor >= n_events:
                    break
                i = self.cursor
                self.cursor += 1
                risk = self._score_one(
                    int(self.data["src"][i]),
                    int(self.data["dst"][i]),
                    int(self.data["t"][i]),
                    self.data["feat"][i].tolist(),
                )
                row = {
                    "t": int(self.data["t"][i]),
                    "src": str(self.names[int(self.data["src"][i])]),
                    "dst": str(self.names[int(self.data["dst"][i])]),
                    "risk": risk,
                    "injected": False,
                    "index": i,
                }
            rows.append(row)
            self.log.append(row)
            if len(self.log) > 800:
                self.log = self.log[-800:]
            if row["risk"] >= self.threshold:
                self._maybe_alert()
        return rows

    def _maybe_alert(self) -> None:
        n = len(self.log)
        src = np.array([self.name_to_id[r["src"]] for r in self.log])
        dst = np.array([self.name_to_id[r["dst"]] for r in self.log])
        t = np.array([r["t"] for r in self.log])
        risk = np.array([r["risk"] for r in self.log])
        path = reconstruct_path(src, dst, t, risk, self.names, self.threshold, seed_event=n - 1, window=7200)
        if len(path["hops"]) < 2 and not any(r.get("injected") for r in self.log[-8:]):
            return
        self.alert = {
            "threshold": self.threshold,
            "path": path["nodes"],
            "hops": path["hops"],
            "delay": path["delay"],
            "explanation": explain_path(path["hops"], path["nodes"]),
        }

    def launch_attack(self) -> list[dict]:
        t_now = int(self.log[-1]["t"]) if self.log else int(self.data["t"][self.cursor])
        self.injected.extend(inject_lateral(self.names, t_now))
        return self.injected

    def graph_payload(self) -> dict:
        hops = self.alert["hops"] if self.alert else []
        path = self.alert["path"] if self.alert else []
        recent = self.log[-12:]
        return {"path": path, "hops": hops, "recent": recent}


engine: Engine | None = None


def get_engine() -> Engine:
    global engine
    if engine is None:
        engine = Engine()
    return engine


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/meta")
def meta() -> dict:
    e = get_engine()
    meta_path = OUT / "meta.json"
    blob = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    metrics_path = ROOT / "artifacts" / "lanl-slice" / "metrics.csv"
    return {
        "threshold": e.threshold,
        "n_nodes": int(e.names.shape[0]),
        "n_events": int(len(e.data["t"])),
        "cursor": e.cursor,
        "has_checkpoint": CKPT.exists(),
        "slice": blob,
        "metrics_csv": metrics_path.read_text(encoding="utf-8") if metrics_path.exists() else "",
    }


@app.post("/api/reset")
def reset() -> dict:
    get_engine().reset()
    return {"ok": True}


@app.post("/api/step")
def step(n: int = Query(40)) -> dict:
    e = get_engine()
    rows = e.step(n=n)
    return {"events": rows, "alert": e.alert, "graph": e.graph_payload(), "cursor": e.cursor}


@app.post("/api/attack")
def attack() -> dict:
    pending = get_engine().launch_attack()
    return {"queued": len(pending), "hops": pending}


@app.get("/api/alert")
def alert() -> dict:
    e = get_engine()
    return {"alert": e.alert, "graph": e.graph_payload()}


def main() -> None:
    import uvicorn

    uvicorn.run("app.server:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
