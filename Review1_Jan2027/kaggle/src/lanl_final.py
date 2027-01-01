# Final LANL analysis on stored scores. Settings come from days 2-7 by a fixed rule; days 8-29 are scored once.
import json, os, time, glob, itertools, gc
import numpy as np, torch
if "find" in globals():
    os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True)
    if not os.path.exists("/tmp/data/lanl"): os.symlink(find("groups.parquet"), "/tmp/data/lanl")
from trail import exp_lanl as x, baselines as bl
from trail.datasets import lanl, DATA
H, D = 3600, 86400
OUT = os.environ.get("OUT", "/kaggle/working"); Z = os.environ.get("Z", "/kaggle/input"); DAYS = int(os.environ.get("DAYS", 30))
T0 = time.time(); log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True); torch.set_num_threads(os.cpu_count())
st = lanl(days=DAYS, flows=False); hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds]); log("rows", len(st))
R = dict(events={}, host_days={}, budget={}, ablation={}, chosen={}, grid={}, dev={}, calibration={}, census=dict(rows=len(st), logins=int(st.meta["n"].sum()), red_logins=int(st.y.sum()), red_rows=int((st.y > 0).sum())))
ALL = (x.START, DAYS * D); save = lambda: x.dump(f"{OUT}/final.json", R)
def table(name, s):
    R["events"][name] = dict(all=x.event_table(s, st, ALL), final=x.event_table(s, st, x.FINAL)); R["host_days"][name] = x.host_days(s, st, x.FINAL)
    log(name, {k: (round(v["ap"], 6), round(v["auc"], 4)) for k, v in R["events"][name].items()}, {k: R["host_days"][name][k] for k in (5, 10, 25)}); save()
KS = (5, 10, 20, 50, 100, 200)
for f in sorted(glob.glob(f"{Z}/**/z_*.npy", recursive=True)):
    nm = os.path.basename(f)[2:-4]; z = np.load(f, mmap_mode="r")[:len(st)].astype(np.float32); assert len(z) == len(st); log("==", nm)
    table(f"{nm}|sum", z.sum(1))
    for v, w in enumerate(("source", "destination", "manner")[-z.shape[1]:]): table(f"{nm}|{w}", z[:, v])
    P = {}
    for g in (True, False):
        p, ea, ec = x.evidence_inputs(z, st, machine, grouped=g); P["grouped" if g else "pooled"] = p
        q = slice(*np.searchsorted(st.t, x.FINAL)); ok = st.y[q] == 0
        R["calibration"][f"{nm}|{'grouped' if g else 'pooled'}"] = dict(e_all=float(ea[q][ok].mean()), e_cond=float(ec[q][ok].mean()), p={str(a): (p[q][ok] <= a).mean(0).tolist() for a in (1e-1, 1e-2, 1e-3, 1e-4, 1e-5)})
        table(f"{nm}|e_{'grouped' if g else 'pooled'}", ea); del p, ea, ec; gc.collect()
    grid = x.choose(st, P, log=log); best = grid[0]; kw = {k: best[k] for k in ("share", "half_life", "stake")}; cal = best["calibration"]; other = "pooled" if cal == "grouped" else "grouped"
    R["chosen"][nm] = {k: best[k] for k in x.RULE}; R["grid"][nm] = [{k: v for k, v in g.items() if k != "runs"} for g in grid]; R["dev"][nm] = best["runs"]; log("chosen", R["chosen"][nm]); save()
    ea, ec = x.to_evidence(P[cal], st, best["repeat"], best["prior"]); run = lambda e, ks, **o: [x.cases(st, *e, x.FINAL, k, **{**kw, **o}) for k in ks]
    R["budget"][nm] = run((ea, ec), KS); save()
    R["ablation"][nm] = {"no evidence flow": run((ea, ec), KS, share=(0., 0., 0.)), "credential evidence only": run((ea, ec), (20, 50), share=(0., 0., .6)), "host evidence only": run((ea, ec), (20, 50), share=(.5, .5, 0.))}; save()
    R["ablation"][nm][f"{other} calibration"] = run(x.to_evidence(P[other], st, best["repeat"], best["prior"]), (20, 50))
    R["ablation"][nm]["no repeat discount"] = run(x.to_evidence(P[cal], st), (20, 50))
    for r in R["budget"][nm] + R["ablation"][nm]["no evidence flow"]: log({k: r[k] for k in ("per_day", "alarms_per_day", "cases_per_day", "true_cases", "red_rows_in_cases", "red_rows", "case_steps_max", "first_red", "first_true_alarm")})
    save(); del z, ea, ec, P; gc.collect()
if "trail_s0" not in R["chosen"]: log("done"); raise SystemExit                  # baselines are needed once
feat = bl.causal_features(st, "cpu"); log("features")
table("Pair rarity (EdgeBank-style)", bl.rarity(feat))
a = int(np.searchsorted(st.t, x.FIT)); table("Isolation Forest", bl.isolation_forest(feat, 0, a))
dv = int(np.searchsorted(st.t, x.DEV[1])); g = np.random.default_rng(0); red = np.flatnonzero(st.y[:dv] > 0); ben = g.choice(np.flatnonzero(st.y[:dv] == 0), min(1_500_000, dv // 2), False)
table("XGBoost (supervised, labels of days 1-7)", bl.xgboost_supervised(feat, st.cats, st.y, np.sort(np.r_[red, ben])))
table("Static GraphSAGE", bl.static_graph(st, a, "cpu")); log("done")
