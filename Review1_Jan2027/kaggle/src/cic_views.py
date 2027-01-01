# Per-family and per-view average precision on CICIDS2018 from the stored scores. Explanation only, and the check of the prediction written in PLAN.md.
import os, subprocess, sys, shutil
os.makedirs("/tmp/data", exist_ok=True); os.symlink(find("cicids2018.parquet"), "/tmp/data/netflow"); os.makedirs("/tmp/npz", exist_ok=True)
for f in glob.glob("/kaggle/input/**/cicids2018_known_route_s*.npz", recursive=True): os.symlink(f, "/tmp/npz/" + os.path.basename(f)); print(f, flush=True)
env = {**os.environ, "TRAIL_DATA": "/tmp/data", "PYTHONPATH": "/tmp/code"}
jobs = [subprocess.Popen([sys.executable, "-m", f"trail.{m}", "cicids2018", "/tmp/npz", "43200", *o], env=env, cwd="/tmp/code") for m, o in (("exp_family_ap", []), ("exp_views", ["/kaggle/working/cicids2018_views.json"]))]
assert [j.wait() for j in jobs] == [0, 0]
shutil.copy("/tmp/npz/cicids2018_trail_family_ap.json", "/kaggle/working/")
