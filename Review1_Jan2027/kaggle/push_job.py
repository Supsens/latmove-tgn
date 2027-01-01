"""Pack code/trail into one private Kaggle GPU script and launch it.  usage: push_job.py NAME job.py [--cpu]"""
import base64, io, json, os, subprocess, sys, zipfile
here = os.path.dirname(os.path.abspath(__file__)); name, job = sys.argv[1], sys.argv[2]
buf = io.BytesIO()
with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    d = os.path.join(here, "..", "code", "trail")
    for f in sorted(os.listdir(d)):
        if f.endswith(".py"):
            z.write(os.path.join(d, f), f"trail/{f}")
head = f'''import base64, io, zipfile, sys, os, glob
zipfile.ZipFile(io.BytesIO(base64.b64decode("{base64.b64encode(buf.getvalue()).decode()}"))).extractall("/tmp/code"); sys.path.insert(0, "/tmp/code")
def find(f): return os.path.dirname(glob.glob(f"/kaggle/input/**/{{f}}", recursive=True)[0])
'''
out = os.path.join(here, "jobs", name); os.makedirs(out, exist_ok=True)
open(os.path.join(out, "run.py"), "w", encoding="utf8").write(head + open(job, encoding="utf8").read())
json.dump({"id": f"supsen/{name}", "title": name, "code_file": "run.py", "language": "python", "kernel_type": "script", "is_private": "true",
           "enable_gpu": "false" if "--cpu" in sys.argv else "true", "enable_internet": "false", "dataset_sources": [], "competition_sources": [],
           "kernel_sources": ["supsen/lm-extract-lanl", "supsen/lm-extract-netflow"] + [f"supsen/{k}" for a in sys.argv if a.startswith("--from=") for k in a[7:].split(",")]}, open(os.path.join(out, "kernel-metadata.json"), "w"))
r = subprocess.run([os.path.expanduser("~/mp-env/Scripts/kaggle.exe"), "kernels", "push", "-p", out] + ([] if "--cpu" in sys.argv else ["--accelerator", "NvidiaTeslaT4"]), capture_output=True, text=True, env={**os.environ, "PYTHONUTF8": "1"})
print((r.stdout + r.stderr).strip()[-400:])
