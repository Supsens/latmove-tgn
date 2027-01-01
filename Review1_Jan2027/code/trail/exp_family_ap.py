"""Per-family average precision for TRAIL on the same test flows XGBoost was scored on. usage: python -m trail.exp_family_ap NAME DIR FIRST_DAY_S"""
import glob, json, sys
import numpy as np, polars as pl
from .datasets import DATA
from .metrics import average_precision

name, d, first_day = sys.argv[1], sys.argv[2], float(sys.argv[3])
q = pl.read_parquet(f"{DATA}/netflow/{name}.parquet", columns=["ms", "src", "dst", "y", "attack"]).sort("ms", "src", "dst", maintain_order=True)
t = (q["ms"].to_numpy() - q["ms"][0]) / 1000.0; y = q["y"].to_numpy(); fam = q["attack"].to_numpy().astype(str)
first = int(np.searchsorted(t, first_day)); nb = int((y[:first] == 0).sum()); y, fam = y[first:], fam[first:]; out = {}
for f in sorted(glob.glob(f"{d}/{name}_known_route_s*.npz")):
    s = np.load(f)["e"][nb:]; assert len(s) == len(y)
    neg = y == 0
    for k in np.unique(fam[~neg]):
        m = neg | (fam == k)
        if (fam == k).sum() >= 100:
            out.setdefault(k, []).append(average_precision(s[m], y[m]))
json.dump(out, open(f"{d}/{name}_trail_family_ap.json", "w"), indent=1); print({k: [round(x, 3) for x in v] for k, v in out.items()})
