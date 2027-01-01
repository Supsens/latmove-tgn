# One job: fit before the red team starts, choose evidence settings on days 2-7, test planted attack chains on days 9-11, export demo scenarios.
import json, os, time, itertools
import numpy as np, torch
if "find" in globals():
    os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True)
    if not os.path.exists("/tmp/data/lanl"): os.symlink(find("groups.parquet"), "/tmp/data/lanl")
from trail import exp_lanl as x, inject
from trail.datasets import lanl, DATA
from trail.evidence import evidence_flow
H, D = 3600, 86400
OUT = os.environ.get("OUT", "/kaggle/working"); T0 = time.time(); log = lambda *a: print(f"[{time.time()-T0:6.0f}s]", *a, flush=True)
DEV = os.environ.get("DEVICE") or ("cuda" if torch.cuda.is_available() else "cpu"); torch.set_num_threads(os.cpu_count())
st = lanl(days=12, flows=False); hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds]); log(DEV, "rows", len(st))
torch.manual_seed(0); m = x.Trail(st.n_host, st.n_cred, st.cat_sizes, seed=0).to(DEV).attach(st, DEV); hist = None
import glob
f = glob.glob(os.environ.get("MODEL", "/kaggle/input/**/model_trail_s0.pt"), recursive=True)   # the same model that the final analysis uses
ck = torch.load(f[0], map_location="cpu", weights_only=True); m.load_state_dict(ck["state"], strict=False)
ck = dict(state=ck["state"], kw={}, cat_sizes=st.cat_sizes, seed=0); BATCH = 4096; log("model", f[0])
red8 = st.t[(st.y > 0) & (st.t >= 8 * D)][0]
spans = {
  "lanl-redteam": (int(red8 // H - 1) * H, 5, dict(name="Real red-team day", blurb="LANL, day 9. Real logins from a real enterprise, including the security team's own break-in exercise.")),
  "lanl-quiet": (10 * D + 8 * H, 6, dict(name="Quiet day: launch your own attack", blurb="LANL, day 11. No red-team activity. Use 'Launch an attack' and watch whether it is caught."))}
C0 = 9 * D; at = sorted({int(np.searchsorted(st.t, q)) for q in [C0, *[v[0] for v in spans.values()]]})
t = time.time(); z, snaps = x.score_with_snapshots(m, st, len(st), at, batch=BATCH); log("scored", round(len(st) / (time.time() - t)), "rows/s"); np.save(f"{OUT}/z.npy", z)
rep = dict(history=hist, rows_per_s=len(st) / (time.time() - t), red_by_day={int(k): int(v) for k, v in zip(*np.unique(st.t[st.y > 0] // D, return_counts=True))})
# ---- design choices: development days only ----
n_dev = int(np.searchsorted(st.t, x.DEV[1])); dv = st if n_dev == len(st) else None
p, ea, ec = x.evidence_inputs(z, st, machine); pu, eau, ecu = x.evidence_inputs(z, st, machine, grouped=False)
late = (st.t >= x.START) & (st.t < x.DEV[1]); grid = []
rep["calibration"] = {k: dict(e_all=float(A[late].mean()), e_cond=float(C[late].mean()), p_le_1e3=(P[late] <= 1e-3).mean(0).tolist(), p_le_1e5=(P[late] <= 1e-5).mean(0).tolist())
                      for k, (P, A, C) in dict(grouped=(p, ea, ec), pooled=(pu, eau, ecu)).items()}
rep["dev_events"] = {k: dict(x.event_table(s, st, x.DEV), host_days=x.host_days(s, st, x.DEV)) for k, s in dict(sum=z.sum(1), source=z[:, 0], destination=z[:, 1], manner=z[:, 2], e_grouped=ea, e_pooled=eau).items()}
flow0 = dict(share=(.6, .1, .3), half_life=24. * H, stake=1.)               # the first design, kept as the "no repeat discount" comparison
rep["first_design"] = [x.cases(st, ea, ec, x.DEV, k, **flow0) for k in x.BUDGETS]; log("first design, alarms per day", [round(q["alarms_per_day"]) for q in rep["first_design"]])
grid = x.choose(st, dict(grouped=p, pooled=pu), log=log); best = grid[0]; rep["grid"] = grid
flow = dict(share=list(best["share"]), half_life=best["half_life"], stake=best["stake"]); rep["chosen"] = {k: best[k] for k in ("calibration", "repeat", "prior", "share", "half_life", "stake", "ok", "excess", "coverage")}; log("chosen", rep["chosen"])
for q in best["runs"]: log({k: q[k] for k in ("per_day", "alarms_per_day", "cases_per_day", "true_cases", "red_rows_in_cases", "red_rows", "case_steps_median", "case_steps_max")})
x.dump(f"{OUT}/dev.json", rep)
# ---- planted chains, days 9-11 ----
days = [9, 10, 11]; new, camps = inject.plant(st, hosts, creds, days, per_day=24)
i0 = int(np.searchsorted(st.t, C0)); assert i0 == np.searchsorted(new.t, C0)
m.attach(st, DEV).restore(snaps[i0])
with torch.no_grad():                                               # safety check: resumed scores must equal the uninterrupted run
    chk, stop = [], min([q for q in at if q > i0] + [len(st)])            # up to the next save point, where batches restart
    for i, j in itertools.islice(st.batches(i0, stop, BATCH), 20): chk.append(m.surprise(*m(i, j)).float().cpu().numpy()); m.observe(i, j)
chk = np.concatenate(chk); err = float(np.abs(chk - z[i0:i0 + len(chk)]).max()); log("resume check, largest difference", err); assert err < 1e-3
m.attach(new, DEV).restore(snaps[i0]); parts = []
with torch.no_grad():
    for i, j in new.batches(i0, len(new), BATCH):
        parts.append(m.surprise(*m(i, j)).float().cpu()); m.observe(i, j)
zn = np.r_[z[:i0], torch.cat(parts).numpy()]; same = new.meta["camp"][i0:] < 0
log("effect of planted events on normal scores", float(np.abs(zn[i0:][same] - z[i0:]).mean()))
P, _, _ = x.evidence_inputs(zn, new, machine, grouped=best["calibration"] == "grouped"); A, C = x.to_evidence(P, new, best["repeat"], best["prior"])
off = int(np.searchsorted(new.t, C0 - D)); k = slice(off, None); N = float(np.searchsorted(st.t, C0) - np.searchsorted(st.t, C0 - D)); chains = {}
def keep(alarm, par): alarm = alarm.copy(); alarm[: i0 - off] = False; return alarm, par
for per_day in (20, 50, 100):
    Av, al, par = evidence_flow(new.t[k], new.src[k], new.dst[k], new.cred[k], A[k], new.n_host, new.n_cred, N / per_day, e_cond=C[k], **flow)
    al, par = keep(al, par); sup = np.maximum(A[k], C[k]); res = {"TRAIL": x.chain_report(new, camps, sup, al, par, off)}
    n_al = int(al.sum())                                            # the two rivals get the same number of alerts as TRAIL raised
    for nm, s in (("Alert, then link", A[k]), ("Encoder score, then link", zn[k].sum(1))):
        cut = np.sort(s[i0 - off:])[-max(n_al, 1)]; f = np.zeros(len(s), bool); f[i0 - off:] = s[i0 - off:] >= cut
        res[nm] = x.chain_report(new, camps, sup, f, x.link_alerts(new, s, f, off), off)
    chains[per_day] = {nm: dict(zip(("overall", "by_strategy"), x.chain_summary(r)), **info, campaigns=r) for nm, (r, info) in res.items()}
    log(per_day, {nm: (v["overall"], v["alarms"], v["cases"], v["true_cases"], round(v["step_precision"], 2)) for nm, v in chains[per_day].items()})
x.dump(f"{OUT}/chains.json", dict(days=days, per_budget=chains, events_per_day=N, example_paths=[dict(c, path=[[int(q) for q in r] for r in c["path"]], side=len(c["side"])) for c in camps]))
np.savez_compressed(f"{OUT}/chains_scores.npz", z=zn[off:].astype(np.float32), off=off)
# ---- demo scenarios ----
m.attach(st, DEV)
for kid, (t0, hrs, info) in spans.items():
    f = f"{OUT}/data/{kid}"
    x.save_bundle(f, dict(id=kid, dataset="LANL", trained_on="LANL, first 34 hours, no attack labels", flow=flow, repeat=best["repeat"], prior=best["prior"], per_day=20, speed=600, has_truth=True, can_inject=True, **info), m, st, (t0, t0 + hrs * H), z, machine, hosts, creds, p=p if best["calibration"] == "grouped" else pu, pooled=best["calibration"] == "pooled")
    torch.save(snaps[int(np.searchsorted(st.t, t0))], f"{f}/snapshot.pt"); torch.save(ck, f"{f}/model.pt")
    log(kid, {n: round(os.path.getsize(f"{f}/{n}") / 1e6, 1) for n in os.listdir(f)})
if OUT == "/kaggle/working":
    import shutil; shutil.make_archive(f"{OUT}/demo", "zip", f"{OUT}/data"); shutil.rmtree(f"{OUT}/data")
log("done")
