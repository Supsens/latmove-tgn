"""Measure single-event scoring latency and sustained throughput of the v2 engine.

Feeds real LANL test-split events through TGN.score + TGN.observe one at a time
(exactly what the real-time console does) and reports latency percentiles and
events/second. Results go to results/realtime_bench.json for the paper.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data.preprocess import load_slice
from src.models.tgn import TGN

CKPT = ROOT / "checkpoints" / "tgn_v2.pt"
OUT = ROOT / "results" / "realtime_bench.json"

N_EVENTS = 3000


def main() -> int:
    data = load_slice()
    names = data["names"]
    model = TGN(int(names.shape[0]), int(data["feat"].shape[1]))
    if CKPT.exists():
        blob = torch.load(CKPT, map_location="cpu", weights_only=False)
        model.load_state_dict(blob["state"])
    model.eval()
    test = np.where(data["split"] == 2)[0][:N_EVENTS]

    lat = []
    t0 = time.perf_counter()
    for i in test:
        s = torch.tensor([int(data["src"][i])], dtype=torch.long)
        d = torch.tensor([int(data["dst"][i])], dtype=torch.long)
        tt = torch.tensor([float(data["t"][i])], dtype=torch.float32)
        f = torch.tensor([data["feat"][i].tolist()], dtype=torch.float32)
        t1 = time.perf_counter()
        with torch.no_grad():
            model.score(s, d, tt, f)
            model.observe(s, d, tt, f)
        lat.append(time.perf_counter() - t1)
    total = time.perf_counter() - t0

    lat_ms = np.asarray(lat) * 1000.0
    res = {
        "n_events": int(len(test)),
        "wall_seconds": round(total, 3),
        "events_per_second": round(len(test) / total, 1),
        "latency_ms_p50": round(float(np.percentile(lat_ms, 50)), 3),
        "latency_ms_p95": round(float(np.percentile(lat_ms, 95)), 3),
        "latency_ms_p99": round(float(np.percentile(lat_ms, 99)), 3),
        "latency_ms_mean": round(float(lat_ms.mean()), 3),
        "device": "cpu",
        "n_nodes": int(names.shape[0]),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
