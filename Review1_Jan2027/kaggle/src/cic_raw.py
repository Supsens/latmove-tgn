import os, torch, warnings; warnings.filterwarnings("ignore"); torch.set_num_threads(os.cpu_count())
os.environ["TRAIL_DATA"] = "/tmp/data"; os.makedirs("/tmp/data", exist_ok=True); os.symlink(find("cicids2018.parquet"), "/tmp/data/netflow")
from trail import exp_netflow as x
L = lambda *a: print(*a, flush=True); O = "/kaggle/working"
x.run("cicids2018", O, "cpu", seeds=(0,), first_day_s=43200, epochs=3, condition="raw", methods=("rarity", "trail", "tgn"), log=L)
