from collect import *
for folder,prefix,files in [
 ('atlas_joint/results','joint_',('metrics.csv','receipt.json')),
 ('atlas_events','',('verify.py',)),
 ('atlas_families/results','',('v1.json.gz','v2.json.gz','cells.csv','models.csv','families.csv','seeds.csv','references.csv','context_cells.csv','context_models.csv','identity_diagnostic.csv','principals.json')),
 ('atlas_families','',('report.py','context.py')),
 ('atlas_lanl','lanl_',('audit.json','models.csv','coverage.csv','historical_means.csv','historical.csv','receipt.json'))]:
    for name in files:save(root/'research'/folder/name,prefix+name)
for n in ['capacity.csv','capacity_cells.csv','paired_ranks.csv']:
    index[n]={'source':'Rebuilt with '+('joint_ranks.py and the joint test predictions' if n.startswith('paired') else 'replay.py from the two compressed family ledgers'),'sha256':digest(out/n)}
save(root/'research/atlas_joint/joint.json','joint_examples.json')
save(root/'research/atlas_public/transfer.json','external_transfer.json')
save(root/'research/atlas_public/receipt.json','external_receipt.json')
for n in ('verify.py','ranks.json.gz'):
    save(root/'research'/'atlas_public'/n,'external_'+n)
for p in (root/'research'/'atlas_public').rglob('*.csv'):
    if p.stat().st_size<1000000:
        save(p,'external_'+p.name)
(out/'sources.json').write_text(json.dumps(index,indent=2,sort_keys=True)+'\n')

