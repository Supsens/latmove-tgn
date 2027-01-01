VARIANTS = [("tgn", dict(use_pairs=False, use_cred=False), 0, 0.0)]
EPOCHS, BATCH, DAYS = 3, 4096, 30
# Job A (GPU): fit on pre-attack hours, then score the whole 58-day stream in time order. Saves raw surprise only.
import json, os, time, gc
import numpy as np, torch
os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True)
if not os.path.exists("/tmp/data/lanl"): os.symlink(find("groups.parquet"), "/tmp/data/lanl")
from trail.datasets import lanl
from trail import exp_lanl as x
T0 = time.time(); log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)
DEV = "cuda" if torch.cuda.is_available() else "cpu"; torch.set_num_threads(os.cpu_count()); log(DEV, os.cpu_count())
st = lanl(days=DAYS, flows=any(v[1].get("use_flows") for v in VARIANTS))
log("rows", len(st), "hosts", st.n_host, "creds", st.n_cred, "red rows", int((st.y > 0).sum()), "red events", int(st.y.sum()), "raw", int(st.meta["n"].sum()))
hist = {}
for name, kw, seed, online in VARIANTS:
    t = time.time()
    m, h, z = x.encoder(st, DEV, seed, epochs=EPOCHS, online_lr=online, batch=BATCH, log=log, **kw)
    np.save(f"/kaggle/working/z_{name}_s{seed}.npy", z.astype(np.float16) if False else z.astype(np.float32))
    torch.save({"state": {k: v.cpu() for k, v in m.state_dict().items()}, "kw": kw, "cat_sizes": st.cat_sizes, "manner": st.meta["manner"]}, f"/kaggle/working/model_{name}_s{seed}.pt")
    hist[f"{name}_s{seed}"] = dict(history=h, seconds=time.time() - t, params=sum(p.numel() for p in m.parameters()), **{k: v for k, v in x.event_table(z.sum(1), st, x.DEV).items()})
    log(name, seed, hist[f"{name}_s{seed}"])
    json.dump(hist, open("/kaggle/working/encode.json", "w"), indent=1, default=float)
    del m, z; gc.collect(); DEV == "cuda" and torch.cuda.empty_cache()
