"""Single-instance cloud queue; durable S3 artifacts and a hard runtime bound."""
import json
import os
import signal
import subprocess
import sys
import time
import zipfile
from pathlib import Path
import boto3

bucket=os.environ['STAR_BUCKET']; prefix=os.environ['STAR_PREFIX'].rstrip('/')
root=Path('/opt/star-v3'); root.mkdir(exist_ok=True)
results=root/'results'; results.mkdir(exist_ok=True)
data=root/'data'; data.mkdir(exist_ok=True)
s3=boto3.client('s3'); deadline=float(os.environ['STAR_TGN_DEADLINE'])

def sync():
    subprocess.run(['aws','s3','sync',str(results),f's3://{bucket}/{prefix}/results/',
        '--exclude','*.tmp','--only-show-errors'],check=False,timeout=100)

def status(job,value):
    target=results/job/'status.json'; target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(value,indent=2)); sync()

subprocess.run(['aws','s3','sync',f's3://{bucket}/{prefix}/results/',str(results),'--only-show-errors'],check=False)
while time.time()<deadline-180:
    response=s3.list_objects_v2(Bucket=bucket,Prefix=prefix+'/jobs/')
    pending=[]
    for obj in response.get('Contents',[]):
        if not obj['Key'].endswith('.json'): continue
        job=json.loads(s3.get_object(Bucket=bucket,Key=obj['Key'])['Body'].read())
        prior=results/job['id']/'status.json'
        if prior.exists():
            state=json.loads(prior.read_text()).get('state')
            if state=='failed':continue
            if state=='completed' and all(Path(p).exists() for p in job.get('required_files',[])):continue
        pending.append(job)
    if not pending:
        try:
            s3.head_object(Bucket=bucket,Key=prefix+'/queue-sealed.json')
            break
        except s3.exceptions.ClientError: time.sleep(20); continue
    for job in sorted(pending,key=lambda j:j['id']):
        if time.time()>=deadline-180: break
        dependencies=job.get('dependencies',[])
        if any(not (results/d/'status.json').exists() or json.loads((results/d/'status.json').read_text()).get('state')!='completed' for d in dependencies): continue
        job_root=root/'jobs'/job['id']; job_root.mkdir(parents=True,exist_ok=True)
        bundle=job_root/'source.zip'
        s3.download_file(bucket,job['bundle'],str(bundle))
        with zipfile.ZipFile(bundle) as z:
            for name in z.namelist():
                resolved=(job_root/name).resolve()
                if not resolved.is_relative_to(job_root.resolve()): raise ValueError('unsafe archive path')
            z.extractall(job_root)
        env=os.environ.copy(); env['PYTHONPATH']=str(job_root/'src')
        env['OMP_NUM_THREADS']='1'; env['MKL_NUM_THREADS']='1'
        env['STAR_RESULTS']=str(results/job['id']); env['STAR_DATA']=str(data)
        env['STAR_TGN_DEADLINE']=str(deadline-300)
        output=results/job['id']; output.mkdir(exist_ok=True)
        status(job['id'],{'state':'running','started':time.time(),'commands':job['commands']})
        returncode=0
        with (output/'job.log').open('a',buffering=1) as log:
            for command in job['commands']:
                command=[sys.executable if x=='PYTHON' else x for x in command]
                child=subprocess.Popen(command,cwd=job_root,env=env,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                last_sync=0
                while child.poll() is None:
                    if time.time()>deadline-140:
                        os.killpg(child.pid,signal.SIGTERM)
                        try: child.wait(timeout=20)
                        except subprocess.TimeoutExpired: os.killpg(child.pid,signal.SIGKILL)
                        break
                    if time.time()-last_sync>60: sync(); last_sync=time.time()
                    time.sleep(5)
                returncode=child.wait()
                if returncode: break
        state='completed' if returncode==0 else ('interrupted' if returncode==75 or time.time()>deadline-180 else 'failed')
        status(job['id'],{'state':state,'finished':time.time(),'returncode':returncode})
    time.sleep(2)
sync()
subprocess.run(['shutdown','-h','now'],check=False)
