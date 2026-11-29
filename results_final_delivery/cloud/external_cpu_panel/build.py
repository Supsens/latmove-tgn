"""Build the private CPU notebook from the pinned pre-existing private Kaggle job without mutating it."""
import hashlib
import json
import argparse
from pathlib import Path

HERE = Path(__file__).resolve().parent
args = argparse.ArgumentParser()
args.add_argument("--version", type=int, choices=(1,2), default=1)
version = args.parse_args().version
OLD = HERE.parents[2] / "results_tgn_jev_study/kev_lanl_detection/external_kaggle/kev_synthetic_auth_private.ipynb"
EXPECTED = "bb9ad82eb5b73e8e5d51df4491956c4a136fd7dc00db37236ba4fa048465f8f8"
assert hashlib.sha256(OLD.read_bytes()).hexdigest() == EXPECTED
n = json.loads(OLD.read_bytes())
n["metadata"].pop("accelerator", None)
n["cells"][0]["source"] = ["# Private CPU reference: two frozen Kev heads on the preregistered 512-row public synthetic test panel.\n"]
s = "".join(n["cells"][1]["source"])
a, b = s.index("os.environ['KEV_ALLOW_FP16']"), s.index("subprocess.run")
s = s[:a] + "assert KAGGLE, 'Hosted private Kaggle CPU required'\n" + s[b:]
if version == 2:
    # v1 reached the release checkpoint but PEFT's optional LoRA dispatcher rejected
    # Kaggle's preinstalled torchao==0.10. No quantization is used by this BF16 route.
    s += "subprocess.run([sys.executable,'-m','pip','uninstall','-y','torchao'],check=True)\n"
    s += "subprocess.run([sys.executable,'-c','from peft.import_utils import is_torchao_available; assert not is_torchao_available()'],check=True)\n"
n["cells"][1]["source"] = s.splitlines(True)
attach = "".join(n["cells"][2]["source"]).split("(WORK/'external_transfer.py').write_bytes",1)[0]
for file in ("panel.py", "PROTOCOL.md"):
    attach += f"(WORK/{file!r}).write_bytes({(HERE/file).read_bytes()!r})\n"
n["cells"][2]["source"] = attach.splitlines(True)
run = """matches = [p.parent for p in INPUT.rglob('manifest.json') if p.parent.name == 'synthetic-auth' and hashlib.sha256(p.read_bytes()).hexdigest() == '831b248179366f3d70ef0e7c79f3de6a0103a0b760e1bd9854d45a6106a3786e']
assert len(matches) == 1
subprocess.run([sys.executable,'-u', str(WORK/'panel.py'), str(WORK), str(matches[0]), '/kaggle/working/kev_panel'],env=env,check=True)
"""
n["cells"][4]["source"] = run.splitlines(True)
for cell in n["cells"][1:]:
    compile("".join(cell["source"]), "<cell>", "exec")
dest = HERE / ("notebook" if version==1 else "notebook_v2")
dest.mkdir(exist_ok=False)
(dest/"kev_cpu_panel.ipynb").write_text(json.dumps(n,indent=1)+"\n", encoding="utf-8")
meta = {"id":"supsen/latmove-kev-synthetic-cpu-panel-20261124", "title":"Latmove Kev Synthetic CPU Panel 20261124",
        "code_file":"kev_cpu_panel.ipynb", "language":"python","kernel_type":"notebook","is_private":True,
        "enable_gpu":False,"enable_tpu":False,"enable_internet":True,
        "dataset_sources":["supsen/latmove-kev-frozen-bundle-20261124/2"],"kernel_sources":["supsen/latmove-synthetic-auth-prep-20261124/1"],
        "competition_sources":[],"model_sources":[]}
(dest/"kernel-metadata.json").write_text(json.dumps(meta,indent=2)+"\n", encoding="utf-8")
