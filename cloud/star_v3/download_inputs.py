"""Fetch public inputs on the cloud worker, never onto the laptop."""
import hashlib
import json
import os
import subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from latmove_tgn.training.cloud_guard import require_cloud

require_cloud()
root=Path(os.environ['STAR_DATA'])/'raw'; root.mkdir(parents=True,exist_ok=True)
def download(name):
    path=root/name
    url='https://lanl.ma.ic.ac.uk/data/cyber1/'+name
    subprocess.run(['curl','--fail','--location','--retry','5','--continue-at','-',
                    '--output',str(path),url],check=True)
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(8*1024*1024),b''): h.update(chunk)
    return {'file':name,'url':url,'bytes':path.stat().st_size,'sha256':h.hexdigest()}
with ThreadPoolExecutor(max_workers=3) as pool:
    receipts=list(pool.map(download,['auth.txt.gz','redteam.txt.gz','flows.txt.gz']))
out=Path(os.environ['STAR_RESULTS']); out.mkdir(exist_ok=True,parents=True)
(out/'download-receipts.json').write_text(json.dumps(receipts,indent=2))
