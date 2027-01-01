"""Build the console's scenarios from real LANL days with the trained model."""
import json, os, sys
import numpy as np, torch
from trail import exp_lanl as x
from trail.datasets import lanl, DATA
H, D = 3600, 86400
flow = json.load(open(sys.argv[1])) if len(sys.argv) > 1 else dict(share=[.4, .3, .3], half_life=86400.0, stake=1.0)
OUT, DST = f"{DATA}/devlanl", "../prototype/data"
st = lanl(days=11, flows=False); hosts, creds = x.names(f"{DATA}/lanl"); machine = np.array(["$@" in c for c in creds])
red8 = st.t[(st.y > 0) & (st.t >= 8 * D)][0]
spans = {
  "lanl-redteam": (int(red8 // H - 1) * H, 5, dict(name="Real red-team day", blurb="LANL, day 9. Real logins from a real enterprise, including the security team's own break-in exercise.", has_truth=True, can_inject=True)),
  "lanl-quiet": (10 * D + 8 * H, 6, dict(name="Quiet day: launch your own attack", blurb="LANL, day 11. No red-team activity. Use 'Launch an attack' and watch whether it is caught.", has_truth=True, can_inject=True))}
ck = torch.load(f"{OUT}/model.pt", weights_only=True)
m = x.Trail(st.n_host, st.n_cred, st.cat_sizes, seed=0); m.load_state_dict(ck["state"], strict=False); m.cuda().attach(st, "cuda")
at = {k: int(np.searchsorted(st.t, v[0])) for k, v in spans.items()}
z, snaps = x.score_with_snapshots(m, st, max(at.values()), list(at.values()))
for k, (t0, hrs, info) in spans.items():
    f = f"{DST}/{k}"
    x.save_bundle(f, dict(id=k, dataset="LANL", trained_on="LANL, first 34 hours, no attack labels", flow=flow, per_day=20, speed=600, **info), m, st, (t0, t0 + hrs * H), z, machine, hosts, creds)
    torch.save(snaps[at[k]], f"{f}/snapshot.pt"); torch.save(ck, f"{f}/model.pt")
    print(k, sum(os.path.getsize(f"{f}/{n}") for n in os.listdir(f)) / 1e6, "MB", flush=True)
