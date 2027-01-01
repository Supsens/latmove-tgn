"""Loaders that turn each dataset into the same time-ordered Stream."""
import json, os
import numpy as np
import polars as pl
from .stream import Stream

DATA = os.environ.get("TRAIL_DATA", "C:/Users/nitro/lanl-data")


def lanl(path=None, days=30, flows=True):
    """Every remote LogOn of LANL days [0, days). A row is the first use of a (credential, source, destination,
    type, outcome) key within an hour; n = raw logins it stands for, n_red = red-team logins among them."""
    path = path or f"{DATA}/lanl"
    g = pl.scan_parquet(f"{path}/groups.parquet").filter(pl.col("t") < days * 86400).sort("t", "src", "dst", "su", maintain_order=True).collect()
    nh, nu = pl.scan_parquet(f"{path}/hosts.parquet").select(pl.len()).collect().item(), pl.scan_parquet(f"{path}/users.parquet").select(pl.len()).collect().item()
    code = (g["atype"].cast(pl.Int64) * 1000 + g["ltype"].cast(pl.Int64) * 10 + g["ok"].cast(pl.Int64)).to_numpy()
    census = json.load(open(f"{path}/census.json"))
    vc = pl.Series(code[:200_000_000]).value_counts().sort("count", descending=True)
    top = vc[vc.columns[0]].to_numpy()[:23]                       # 23 commonest manners + 1 "other"
    table = np.full(int(code.max()) + 1, 23); table[top] = np.arange(len(top))
    a, l = [x[1] for x in census["atypes"]], [x[1] for x in census["ltypes"]]
    names = [f"{a[c // 1000]} / {l[c // 10 % 100]}" + ("" if c % 10 else " (failed)") for c in top] + ["other"]
    f = None
    if flows:
        q = pl.scan_parquet(f"{path}/flows_hour.parquet").filter(pl.col("hour") < days * 24).collect()
        f = {k: q[k].to_numpy() for k in ("hour", "src", "dst", "flows", "bytes", "tcp")}
    y = g["n_red"].to_numpy()
    return Stream(g["t"].to_numpy(), g["src"].to_numpy(), g["dst"].to_numpy(), g["su"].to_numpy(), table[code][:, None], nh, nu, (24,), y=y, flows=f,
                  meta=dict(n=g["n"].to_numpy(), t_red=g["t_red"].to_numpy(), manner=names, name="LANL"))


def netflow(name, path=None, n_service=47):
    """NF-UNSW-NB15-v3 / NF-CICIDS2018-v3. No user names; manner = service class then size class."""
    path = path or f"{DATA}/netflow"
    d = pl.read_parquet(f"{path}/{name}.parquet").sort("ms", "src", "dst", maintain_order=True)
    nh = int(max(d["src"].max(), d["dst"].max())) + 1
    port = d["dport"].to_numpy().astype(np.int64); proto = d["proto"].to_numpy().astype(np.int64)
    svc = proto * 100000 + np.where(port < 10000, port, 99999)
    first = svc[: len(svc) // 4]                                   # vocabulary from the early part only
    v, c = np.unique(first, return_counts=True); top = v[np.argsort(-c)][:n_service]
    order = np.argsort(top); pos = np.searchsorted(top[order], svc).clip(max=len(top) - 1)
    service = np.where(top[order][pos] == svc, order[pos], n_service)
    b = lambda x, e: np.digitize(x.to_numpy(), e)
    size = b(d["in_bytes"], [100, 400, 1500, 10000]) * 25 + b(d["out_bytes"], [1, 200, 1500, 20000]) * 5 + b(d["in_pkts"], [2, 5, 12, 50])
    t = (d["ms"].to_numpy() - d["ms"][0]) / 1000.0
    num = np.stack([np.log1p(d[k].to_numpy().astype(float)) for k in ("in_bytes", "out_bytes", "in_pkts", "out_pkts")] +
                   [np.log1p((d["ms_end"] - d["ms"]).to_numpy().astype(float)), proto.astype(float), d["flags"].to_numpy().astype(float), np.minimum(port, 49152).astype(float)], 1).astype(np.float32)
    return Stream(t, d["src"].to_numpy(), d["dst"].to_numpy(), np.full(len(t), -1), np.stack([service, size], 1), nh, 0, (n_service + 1, 125),
                  y=d["y"].to_numpy().astype(int), meta=dict(attack=d["attack"].to_numpy(), num=num, n=np.ones(len(t), int), name=name, ms0=int(d["ms"][0])))
