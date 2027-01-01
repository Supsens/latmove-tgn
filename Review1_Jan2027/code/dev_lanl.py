"""Local development run: days 0-11 only. Fits TRAIL, looks at development days 2-7, writes the demo bundles."""
import json, os, sys, time
import numpy as np, torch
from trail import exp_lanl as x
from trail.datasets import lanl, DATA
T = time.time(); log = lambda *a: print(f"[{time.time()-T:5.0f}s]", *a, flush=True)
OUT = f"{DATA}/devlanl"; os.makedirs(OUT, exist_ok=True)
st = lanl(days=11, flows=False); log("rows", len(st), "red rows", int((st.y > 0).sum()))
torch.manual_seed(0)
m = x.Trail(st.n_host, st.n_cred, st.cat_sizes, seed=0).cuda().attach(st, "cuda")
a, b = np.searchsorted(st.t, [x.FIT, x.VAL])
h = x.fit(m, st, a, b, epochs=3, log=log)
torch.save(dict(state={k: v.cpu() for k, v in m.state_dict().items()}, kw={}, cat_sizes=st.cat_sizes, seed=0), f"{OUT}/model.pt")
z = x.score(m, st, log=log); np.save(f"{OUT}/z.npy", z)
for n, s in dict(sum=z.sum(1), source=z[:, 0], destination=z[:, 1], manner=z[:, 2]).items():
    log(n, x.event_table(s, st, x.DEV))
