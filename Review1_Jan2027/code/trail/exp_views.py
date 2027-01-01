"""Which habit gives each attack family away? Average precision of every single view, per family, on the test flows.
Explanation only: computed after the results, never used to change the model. usage: python -m trail.exp_views NAME DIR FIRST_DAY_S OUT"""
import glob, json, sys
import numpy as np, polars as pl
from .datasets import DATA
from .metrics import average_precision as ap

name, d, first_day, out = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
V = ("destination", "service", "size")
q = pl.read_parquet(f"{DATA}/netflow/{name}.parquet", columns=["ms", "src", "dst", "y", "attack"]).sort("ms", "src", "dst", maintain_order=True)
t = (q["ms"].to_numpy() - q["ms"][0]) / 1000.0; y = q["y"].to_numpy(); fam = q["attack"].to_numpy().astype(str)
first = int(np.searchsorted(t, first_day)); nb = int((y[:first] == 0).sum()); y, fam = y[first:], fam[first:]; res = {}
fams = [str(f) for f in np.unique(fam[y == 1]) if (fam == f).sum() >= 100]
for c in ("known_route", "raw"):
    fs = sorted(glob.glob(f"{d}/{name}_{c}_s*.npz")); R = []
    for f in fs:
        p = np.load(f)["p"][nb:]; assert len(p) == len(y)
        row = {"all": [ap(-p[:, v], y) for v in range(3)]}
        for k in fams:
            m = (y == 0) | (fam == k); row[k] = [ap(-p[m, v], y[m]) for v in range(3)]
        R.append(row)
    if R:
        res[c] = dict(seeds=len(R), views=V, ap={k: np.mean([r[k] for r in R], 0).tolist() for k in R[0]}, chance={k: float((y == 1).mean() if k == "all" else (fam == k).sum() / ((fam == k).sum() + (y == 0).sum())) for k in R[0]})
json.dump(res, open(out, "w"), indent=1)
for c, r in res.items():
    print(c, r["seeds"]); [print(f"  {k:15s} chance {r['chance'][k]:.4f}", dict(zip(V, np.round(v, 4)))) for k, v in r["ap"].items()]
