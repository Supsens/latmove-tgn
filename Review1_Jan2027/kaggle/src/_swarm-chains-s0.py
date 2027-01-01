SEED = 0
# Swarm watch on the planted chains of days 9 to 11 (the 72 campaigns of chains.json), with the frozen rule, run once per model.
# Question: which of the two levels sees a single intruder? Every campaign is judged alone, as in swarm_final.py.
import json, os, time, glob
import numpy as np, torch
if "find" in globals():
    os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True)
    if not os.path.exists("/tmp/data/lanl"): os.symlink(find("groups.parquet"), "/tmp/data/lanl")
from trail import exp_lanl as x, exp_swarm as xs, inject
from trail.datasets import lanl, DATA
from trail.evidence import p_to_e
from trail.swarm import fisher
D = 86400; OUT = os.environ.get("OUT", "/kaggle/working"); T0 = time.time(); log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)
DEV = "cuda" if torch.cuda.is_available() else "cpu"; torch.set_num_threads(os.cpu_count()); span = (9 * D, 12 * D)
st = lanl(days=12, flows=False); hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds]); log(DEV, "rows", len(st))
new, chains = inject.plant(st, hosts, creds, [9, 10, 11], per_day=24); camp = new.meta["camp"]; new.meta["agent"] = np.where(camp >= 0, 0, -1); camps = []
for c in chains:
    r = sorted(tuple(int(v) for v in q) for q in list(c["path"]) + list(c["side"]))
    camps.append(dict(id=c["id"], part="chain", mode=c["strategy"], agents=1, steps=len(r), hops=c["hops"], length=r[-1][0] - r[0][0], day=c["day"], t0=r[0][0], t1=r[-1][0], rows=r))
log("chains", len(camps), "logins", len(new) - len(st))
f = glob.glob(f"/kaggle/input/**/model_trail_s{SEED}.pt", recursive=True)[0]; torch.manual_seed(SEED)
m = x.Trail(new.n_host, new.n_cred, new.cat_sizes, seed=SEED).to(DEV).attach(new, DEV); m.load_state_dict(torch.load(f, map_location="cpu", weights_only=True)["state"], strict=False)
z = x.score(m, new, batch=4096, log=log); log("scored with", f); del m
p, _, _ = x.evidence_inputs(z, new, machine, ref=camp < 0); del z; log("p-values")
q = xs.discounted(p, new, D, 1e4); e = p_to_e(q); e[new.t < x.VAL] = 1.0; A, C = e.mean(1), e[:, 1:].mean(1); del e
N = float(np.diff(np.searchsorted(st.t, [span[0] - D, span[0]]))[0]); flow = dict(share=(.3, .6, .1), half_life=21600., stake=.5)
res = dict(part="chains", seed=SEED, events_per_day=N, camps=[{**c, "rows": [list(r) for r in c["rows"]]} for c in camps], path={}, swarm={}, quiet={})
save = lambda: x.dump(f"{OUT}/swarm_chains_s{SEED}.json", res)
for k in (20, 50):
    res["path"][str(k)] = xs.path_layer(new, camps, A, C, N / k, flow); log("path layer, budget", k, float(np.mean([r["caught"] for r in res["path"][str(k)]]))); save()
for name, j in dict(trail=fisher(q), first_time=xs.first_pairs(new, camps)).items():
    j[new.t < x.START] = 1.0; r, w = xs.swarm_layer(new, camps, j, N, log=log); res["swarm"][name], res["quiet"][name] = r, xs.quiet_days(new, w, span)
    log("swarm watch,", name, float(np.mean([v["caught"] for v in r])), {k: v for k, v in res["quiet"][name].items() if k != "cases_list"}); save()
log("done")
