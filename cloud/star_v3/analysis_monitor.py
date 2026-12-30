"""Regenerate new completed predictions on the bounded cloud worker only."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from latmove_tgn.training.cloud_guard import require_cloud

require_cloud()
root=Path('/opt/star-v3/results');out=root/'008-analysis';out.mkdir(exist_ok=True)
deadline=int(Path('/opt/star-v3/start-time').read_text())+int(Path('/opt/star-v3/runtime-seconds').read_text())-420
os.environ['STAR_TGN_DEADLINE']=str(deadline)
roots=[root/'004-synthetic',root/'006-train-auth',root/'007-train-flow']
last=None
while time.time()<deadline:
    count=sum(sum(1 for p in r.rglob('complete.json') if p.parent.parent.name=='runs') for r in roots)
    if count and count!=last:
        with (out/'job.log').open('a',buffering=1) as log:
            try:
                code=subprocess.run([sys.executable,'cloud/star_v3/regenerate_research.py',*[str(r) for r in roots],'--output',str(out)],stdout=log,stderr=subprocess.STDOUT,timeout=max(1,deadline-time.time()),check=False).returncode
            except subprocess.TimeoutExpired:
                code=75
                log.write('Analysis deadline reached; completed comparison files remain resumable.\n')
        status=out/'status.json.tmp'
        status.write_text(json.dumps({'state':'completed-snapshot' if code==0 else 'interrupted' if code==75 else 'failed','returncode':code,'run_count':count,'updated':time.time()},indent=2))
        status.replace(out/'status.json')
        subprocess.run(['/opt/star-venv/bin/aws','s3','sync',str(out),'s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/008-analysis/','--exclude','*.tmp','--only-show-errors'],timeout=100,check=False)
        if code:raise SystemExit(code)
        last=count
    time.sleep(min(1800,max(0,deadline-time.time())))
