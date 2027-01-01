"""Design choices on development days only (hour 41 to day 8). Prints a small grid; final days are never touched here."""
import json, itertools, time
import numpy as np
from trail import exp_lanl as x
from trail.datasets import lanl, DATA
from trail.evidence import p_to_e
OUT = f"{DATA}/devlanl"; T = time.time(); log = lambda *a: print(f"[{time.time()-T:4.0f}s]", *a, flush=True)
st = lanl(days=8, flows=False); z = np.load(f"{OUT}/z.npy", mmap_mode="r")[:len(st)]
hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds])
log(len(st))
for grouped in (True, False):
    p, ea, ec = x.evidence_inputs(z, st, machine, grouped=grouped)
    late = st.t >= x.START
    log("grouped", grouped, "mean e_all", ea[late].mean().round(3), "mean e_cond", ec[late].mean().round(3), "P(p<=1e-3)", (p[late] <= 1e-3).mean(0).round(5), "P(p<=1e-5)", (p[late] <= 1e-5).mean(0))
    y = (st.y > 0) & late
    log(" red p median", np.median(p[y], 0), "red e_all quantiles", np.quantile(ea[y], [.1, .5, .9]).round(1))
    log(" event e_all", x.event_table(ea, st, x.DEV), "host-days", {k: v for k, v in x.host_days(ea, st, x.DEV).items() if k in (5, 10, 25, 'median_rank')})
    for share, hl, stake in [((.4, .3, .3), 86400., 1.), ((.5, .2, .3), 86400., 1.), ((.4, .3, .3), 21600., 1.), ((.4, .3, .3), 86400., .5)]:
        r = [x.cases(st, ea, ec, x.DEV, k, share=share, half_life=hl, stake=stake) for k in (5, 20, 50)]
        log("  ", share, hl, stake, [(q["per_day"], round(q["alarms_per_day"], 1), q["true_alarms"], q["red_rows_on_paths"]) for q in r], "red rows", r[0]["red_rows"])
    np.savez(f"{OUT}/e_{'g' if grouped else 'u'}.npz", p=p.astype(np.float32), ea=ea.astype(np.float32), ec=ec.astype(np.float32))
