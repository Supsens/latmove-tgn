"""Recreate compact source snapshot from the project; not required for typesetting."""
import csv,json,hashlib,shutil
from pathlib import Path
here=Path(__file__).resolve().parent
root=here.parents[1]
out=here/'source'/'evidence'
journal=root/'paper/journal-integrated/evidence'
observed=root/'delivery/observed-edition/evidence'
digest=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
index={}
def save(path,new):
    f=out/new
    if not path.is_file():
        print('Missing:',path)
        return
    shutil.copyfile(path,f)
    index[new]={'source':path.relative_to(root).as_posix(),'sha256':digest(f)}
for path,new in [('historical/supervised_shadow/comparison.csv','supervised.csv'),('historical/lanl_flow/matched_full.csv','broader.csv'),('observed/lanl/terminals.csv','terminals.csv'),('observed/lanl/summary.json','coverage.json'),('observed/fit/path-model.json','full.json'),('observed/fit/development-receipt.json','fit.json'),('continuity/synthetic_budgets.csv','synthetic.csv'),('continuity/synthetic_receipt.json','simulation.json'),('replication/protocol.json','protocol.json'),('replication/provenance.json','provenance.json'),('replication/blocks.csv','replication.csv'),('public/alibaba_rpc.json','rpc0.json'),('public/alibaba_followup.json','rpc12.json'),('public/alibaba_followup_protocol.json','rpc_design.json'),('public/alibaba_attrition.json','rpc_stages.json'),('observed/study-confirm/comparison.csv','confirmation.csv'),('observed/study-confirm/paired.csv','paired_confirmation.csv'),('observed/study/comparison.csv','fast.csv'),('observed/study-slow/comparison.csv','slow.csv')]:
    save(journal/path,new)
for path in [root/'research/tracepoint_atlas/results',root/'research/atlas_events']:
    for p in path.glob('*'):
        if p.suffix=='.csv' or (p.suffix=='.json' and p.stat().st_size<1500000):
            save(p,p.name)
ids=('78e67c0d','f401fc0e','3cc49d4d')
example={}
def selected(s):return s.startswith(ids)
for name in ('capture-confirm/passive.jsonl','capture-confirm/receipts.jsonl','study-confirm/candidates.csv','study-confirm/queues.csv'):
    p=observed/name
    if p.suffix=='.jsonl':
        rows=[r for r in map(json.loads,p.read_text().splitlines()) if selected(r['event_id'])]
    else:
        rows=[r for r in csv.DictReader(p.open(encoding='utf-8')) if r['arm']=='calibrated' and selected(r['first_event_id']) and selected(r['terminal_event_id'])]
    example[p.stem]={'file':p.relative_to(root).as_posix(),'source_sha256':digest(p),'rows':rows}
(out/'example.json').write_text(json.dumps(example,indent=2)+'\n')
index['example.json']={'source':'Three records and their pairings. File names and input hashes are embedded.','sha256':digest(out/'example.json')}
(out/'sources.json').write_text(json.dumps(index,indent=2,sort_keys=True)+'\n')
