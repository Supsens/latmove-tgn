"""Summarize saved measurements only; never trains or prepares experiment data."""
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path

root=Path(__file__).resolve().parents[2]
out=Path(__file__).resolve().parent
groups=defaultdict(list);sources=[]
for path in sorted((root/'artifacts/star-v3/004-synthetic').rglob('manifest.json')):
    row=json.loads(path.read_text())
    if row.get('format')!='star-v3-run' or row['protocol'].get('generator_seed')!=20261106:continue
    marker=path.parent/'complete.json'
    if not marker.exists():continue
    expected=json.loads(marker.read_text())['artifact_hashes']['manifest.json']
    actual=hashlib.sha256(path.read_bytes()).hexdigest()
    if actual!=expected:raise ValueError(f'Changed manifest: {path}')
    groups[row['model_name']].append(row['metrics']['average_precision'])
    sources.append({'path':str(path.relative_to(root)),'sha256':actual,'seed':row['seed'],
                    'technique':row['protocol']['held_out_technique'],'model':row['model_name']})
assert len(groups)==15 and all(len(v)==20 for v in groups.values()),{k:len(v) for k,v in groups.items()}
with (out/'preliminary_table.csv').open('w',newline='') as file:
    writer=csv.writer(file);writer.writerow(['model','mean_ap','setting_seed_rows','generator_seed'])
    for model,values in sorted(groups.items(),key=lambda item:-sum(item[1])/len(item[1])):
        writer.writerow([model,sum(values)/len(values),len(values),20261106])
(out/'preliminary_table_provenance.json').write_text(json.dumps({'status':'partial first-background descriptive summary',
    'source':'saved run manifests; full prediction regeneration is cloud-only','independent_replicates':False,
    'reference_warning':'first-background official reference results predate numerical memory-commit integration correction',
    'sources':sources},indent=2))
print((out/'preliminary_table.csv').read_text())
