"""Gives the demo networks the days before their log part, as the swarm watch counted them in the experiment (real traffic only, no attacks).
usage: python add_swarm_history.py ../results/raw/lanl/swarm_final_s0.json       (networks that you import yourself count their own history)"""
import json, os, sys
import numpy as np
H = os.path.dirname(os.path.abspath(__file__)); R = json.load(open(sys.argv[1], encoding="utf8")); q = R["hours"]["trail"]
for name in ("lanl-quiet", "lanl-redteam"):
    i = json.load(open(os.path.join(H, "data", name, "info.json"), encoding="utf8")); n = int(i["t0"] // 3600 - q["h0"])
    assert 72 <= n <= len(q["logins"]), (name, n, len(q["logins"]))
    np.savez_compressed(os.path.join(H, "data", name, "swarm.npz"), h0=q["h0"], logins=np.array(q["logins"][:n], float), peaks=np.array(q["peaks"][:n], int), per_day=R["events_per_day"])
    print(name, n, "hours, highest counts of the last week:", np.array(q["peaks"][max(0, n - 168):n]).max(0).tolist())
