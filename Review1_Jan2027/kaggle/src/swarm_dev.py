# Swarm development run: days 2-7 only. Plants swarms on days 3-7, scores them with the frozen TRAIL model, runs the path layer, exports odd logins.
import json, os, time, glob
import numpy as np, torch
if "find" in globals():
    os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True)
    if not os.path.exists("/tmp/data/lanl"): os.symlink(find("groups.parquet"), "/tmp/data/lanl")
from trail import exp_lanl as x, exp_swarm as xs, swarm_sim as sim
from trail.datasets import lanl, DATA
from trail.evidence import p_to_e
D = 86400; OUT = os.environ.get("OUT", "/kaggle/working"); T0 = time.time(); log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)
DEV = "cuda" if torch.cuda.is_available() else "cpu"; torch.set_num_threads(os.cpu_count())
st = lanl(days=8, flows=False); hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds]); log(DEV, "rows", len(st))
new, camps = sim.plant_swarms(st, hosts, creds, [3, 4, 5, 6, 7], REPEATS, seed=101); log("swarms", len(camps), "logins", len(new) - len(st))
f = glob.glob(f"/kaggle/input/**/model_trail_s{SEED}.pt", recursive=True)[0]; torch.manual_seed(SEED)
m = x.Trail(new.n_host, new.n_cred, new.cat_sizes, seed=SEED).to(DEV).attach(new, DEV); m.load_state_dict(torch.load(f, map_location="cpu", weights_only=True)["state"], strict=False)
z = x.score(m, new, batch=4096, log=log); log("scored with", f)
camp = new.meta["camp"]; p, _, _ = x.evidence_inputs(z, new, machine, ref=camp < 0); log("p-values")
q = xs.discounted(p, new, D, 1e4); e = p_to_e(q); e[new.t < x.VAL] = 1.0; A, C = e.mean(1), e[:, 1:].mean(1)
N = float(np.diff(np.searchsorted(st.t, [x.START - D, x.START]))[0]); flow = dict(share=(.3, .6, .1), half_life=21600., stake=.5); res = {}
for k in (20, 50):
    res[k] = xs.path_layer(new, camps, A, C, N / k, flow); log("path layer, budget", k)
    for c, v in xs.table(camps, res[k]).items(): log("  ", c, v)
keep = (p.min(1) <= 0.02) & (new.t >= x.START) | (camp >= 0); i = np.flatnonzero(keep); log("kept rows", len(i), "of", len(new))
np.savez_compressed(f"{OUT}/odd_s{SEED}.npz", row=i.astype(np.int32), t=new.t[i].astype(np.int32), src=new.src[i].astype(np.int32), dst=new.dst[i].astype(np.int32), cred=new.cred[i].astype(np.int32),
                    manner=new.cats[i, 0].astype(np.int8), p=p[i].astype(np.float32), q=q[i].astype(np.float32), red=(new.y[i] > 0), camp=camp[i].astype(np.int32), agent=new.meta["agent"][i].astype(np.int16), machine=machine)
b = camp < 0; w = (new.t[b] // 300).astype(np.int64); nw = int(w.max()) + 1; uni = lambda v: np.bincount(np.unique(w * 100000 + v[b]) // 100000, minlength=nw)
np.savez_compressed(f"{OUT}/load.npz", rows=np.bincount(w, minlength=nw), src=uni(new.src.astype(np.int64)), cred=uni(new.cred.astype(np.int64)), dst=uni(new.dst.astype(np.int64)))
x.dump(f"{OUT}/swarm_dev_s{SEED}.json", dict(events_per_day=N, seed=SEED, camps=[{**c, "rows": [[int(v) for v in r] for r in c["rows"]]} for c in camps], path={str(k): v for k, v in res.items()}, manner=st.meta["manner"]))
log("done")
