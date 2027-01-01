SEED, REPEATS, PART = 0, 30, "final"
# Swarm runs with the frozen TRAIL models. PART "dev": days 3-7, to check the code. PART "final": days 8-29, run once after the design was written down in PLAN.md.
import json, os, time, glob
import numpy as np, torch
if "find" in globals():
    os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True)
    if not os.path.exists("/tmp/data/lanl"): os.symlink(find("groups.parquet"), "/tmp/data/lanl")
from trail import exp_lanl as x, exp_swarm as xs, swarm_sim as sim
from trail.datasets import lanl, DATA
from trail.evidence import p_to_e
from trail.swarm import fisher
D = 86400; OUT = os.environ.get("OUT", "/kaggle/working"); T0 = time.time(); log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)
DEV = "cuda" if torch.cuda.is_available() else "cpu"; torch.set_num_threads(os.cpu_count())
final = PART == "final"; span = x.FINAL if final else (5 * D, 8 * D); days = list(range(8, 30)) if final else [3, 4, 5, 6, 7]
st = lanl(days=30 if final else 8, flows=False); hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds]); log(DEV, "rows", len(st))
new, camps = sim.plant_swarms(st, hosts, creds, days, REPEATS, seed=2027 if final else 101); log("swarms", len(camps), "logins", len(new) - len(st))
f = glob.glob(f"/kaggle/input/**/model_trail_s{SEED}.pt", recursive=True)[0]; torch.manual_seed(SEED)
m = x.Trail(new.n_host, new.n_cred, new.cat_sizes, seed=SEED).to(DEV).attach(new, DEV); m.load_state_dict(torch.load(f, map_location="cpu", weights_only=True)["state"], strict=False)
z = x.score(m, new, batch=4096, log=log); log("scored with", f); del m
camp = new.meta["camp"]; p, _, _ = x.evidence_inputs(z, new, machine, ref=camp < 0); del z; log("p-values")
q = xs.discounted(p, new, D, 1e4); e = p_to_e(q); e[new.t < x.VAL] = 1.0; A, C = e.mean(1), e[:, 1:].mean(1); del e
N = float(np.diff(np.searchsorted(st.t, [span[0] - D, span[0]]))[0]); flow = dict(share=(.3, .6, .1), half_life=21600., stake=.5)
res = dict(part=PART, seed=SEED, events_per_day=N, camps=[{**c, "rows": [[int(v) for v in r] for r in c["rows"]]} for c in camps], path={}, swarm={}, quiet={}, hours={})
save = lambda: x.dump(f"{OUT}/swarm_{PART}_s{SEED}.json", res)
for k in (20, 50):
    res["path"][str(k)] = xs.path_layer(new, camps, A, C, N / k, flow); log("path layer, budget", k); save()
joint = dict(trail=fisher(q), no_discount=fisher(p), first_time=xs.first_pairs(new, camps))
for name, j in joint.items():
    j[new.t < x.START] = 1.0; r, w = xs.swarm_layer(new, camps, j, N, log=log); res["swarm"][name], res["quiet"][name] = r, xs.quiet_days(new, w, span); res["hours"][name] = dict(h0=w.h0, logins=w.logins, peaks=w.peaks)
    log("swarm watch,", name, {k: v for k, v in res["quiet"][name].items() if k != "cases_list"}); save()
    log("  caught by cell", {"|".join(map(str, k)): (v[0], round(v[1], 2)) for k, v in xs.table(camps, [{**c, "in_cases": 0} for c in r]).items()} if not final else "saved")
i = np.flatnonzero((joint["trail"] <= 1e-3) & (new.t >= x.START) | (camp >= 0) | (new.y > 0)); log("kept rows", len(i), "of", len(new))
np.savez_compressed(f"{OUT}/odd_{PART}_s{SEED}.npz", row=i.astype(np.int32), t=new.t[i].astype(np.int32), src=new.src[i].astype(np.int32), dst=new.dst[i].astype(np.int32), cred=new.cred[i].astype(np.int32), manner=new.cats[i, 0].astype(np.int8),
                    p=p[i].astype(np.float32), q=q[i].astype(np.float32), joint=joint["trail"][i], first=(joint["first_time"][i] == 0), load=np.bincount(st.t // 60), red=(new.y[i] > 0), camp=camp[i].astype(np.int32), agent=new.meta["agent"][i].astype(np.int16), machine=machine)
log("done")
