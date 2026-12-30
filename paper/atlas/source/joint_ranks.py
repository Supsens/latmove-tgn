"""Rebuild the small, tagged-only rank ledger from the paired test predictions."""
import sys,hashlib,json,csv
from pathlib import Path
import polars as pl
import numpy as np
root=Path(__file__).resolve().parent/'evidence'
directory=Path(sys.argv[1])
out=Path(sys.argv[2])
file=directory/'test.parquet'
receipt=json.loads((directory/'receipt.json').read_bytes())
assert hashlib.sha256(file.read_bytes()).hexdigest()==receipt['outputs']['test.parquet']
frame=pl.read_parquet(file)
y=frame['label'].to_numpy().astype(bool)
ids=frame['event_id'].to_numpy()
times=frame['timestamp'].to_numpy()
tags={int(r['id']):r for r in csv.DictReader((root/'tagged_ranks.csv').open())}
assert set(ids[y])==set(tags)
cover=np.isin(ids,[i for i,r in tags.items() if r['covered']=='True'])
rows=[dict(id=int(i),covered=bool(c)) for i,c in zip(ids[y],cover[y],strict=True)]
for model,m in receipt['models'].items():
    s=frame[model].to_numpy()
    cut=m['rule']['threshold']
    alerts=s>=cut if m['rule']['threshold_semantics']=='inclusive' else s>cut
    ap=0.
    for r in rows:
        i=int(np.flatnonzero(ids==r['id'])[0])
        rank=1+int((s>s[i]).sum())
        last=int((s>=s[i]).sum())
        assert not any(rank<=k<last for k in (25,50,100,152,246,500,1000))
        r[model+"_last"]=last
        r[model]=rank
        r[model+'_flag']=bool(alerts[i])
        ap+=float((s[y]>=s[i]).sum())/last/len(rows)
    print(model,'first',times[y&alerts].min()-times[y].min(),'AP',ap,'alert-tag-context',int((y&cover&alerts).sum()),
          [sum(r[model]<=k for r in rows) for k in [25,50,100,152,246,500,1000]])
with out.open('w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
    w.writeheader()
    w.writerows(rows)


