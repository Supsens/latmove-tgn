"""SSM/systemd-launched independent job with S3 logs and deadline recovery."""
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

parser=argparse.ArgumentParser();parser.add_argument('job_file');args=parser.parse_args()
job=json.loads(Path(args.job_file).read_text());root=Path('/opt/star-v3/results')
out=root/job['id'];out.mkdir(parents=True,exist_ok=True)
env=os.environ.copy();env['STAR_RESULTS']=str(out);env['STAR_DATA']='/opt/star-v3/data'
env['STAR_TGN_CLOUD']='1';env['PYTHONPATH']=str(Path.cwd()/'src');env['OMP_NUM_THREADS']='1';env['MKL_NUM_THREADS']='1'
runtime_path=Path('/opt/star-v3/runtime-seconds')
runtime=int(runtime_path.read_text()) if runtime_path.exists() else 21000
deadline=float(os.environ.get('STAR_TGN_DEADLINE',int(Path('/opt/star-v3/start-time').read_text())+runtime))
env['STAR_TGN_DEADLINE']=str(deadline-300)
target='s3://mlcha-2026-908768512420/latmove/star-v3-20261106/results/'


def sync():
    subprocess.run(['/opt/star-venv/bin/aws','s3','sync',str(root),target,'--exclude','*.tmp','--only-show-errors'],timeout=100,check=False)


def status(state,**fields):
    temp=out/'status.json.tmp';temp.write_text(json.dumps({'state':state,'updated':time.time(),**fields},indent=2))
    temp.replace(out/'status.json');sync()


status('running',commands=job['commands'])
code=0
with (out/'job.log').open('a',buffering=1) as log:
    for command in job['commands']:
        status('running',command=command)
        command=[sys.executable if part=='PYTHON' else part for part in command]
        child=subprocess.Popen(command,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        last_sync=0
        while child.poll() is None:
            if time.time()>deadline-180:
                os.killpg(child.pid,signal.SIGTERM)
                try:child.wait(timeout=20)
                except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL)
                break
            if time.time()-last_sync>60:sync();last_sync=time.time()
            time.sleep(5)
        code=child.wait()
        if code:break
status('completed' if code==0 else 'interrupted' if code==75 or time.time()>deadline-600 else 'failed',returncode=code)
sys.exit(code)
