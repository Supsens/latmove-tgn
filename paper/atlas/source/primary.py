"""Generate primary-study tables, event-level evidence figure and path comparisons."""
from exhibits import *
import gzip

paired=rows('paired_ranks')
tags={r['id']:r for r in ranks}
joint=[]
for r in rows('joint_metrics'):
    if r['split']!='test':continue
    seed=r['seed']
    m=r['model']+'-'+seed
    y=[a for a in paired if a[m+'_flag']=='True']
    assert len(y)==int(r['matches'])
    assert sum(a['covered']=='True' for a in y)==2
    delay=min(int(tags[t['id']]['timestamp']) for t in y)-min(int(t['timestamp']) for t in tags.values())
    assert delay==64
    ap=sum(sum(int(v[m])<=int(t[m]) for v in paired)/int(t[m+'_last']) for t in paired)/50
    assert abs(ap-float(r['average_precision']))<1e-12
    if r['model']=='auth' and seed!='42':joint.append(r'\addlinespace[2pt]')
    joint.append([seed if r['model']=='auth' else '',r['model'].title(),f'{ap:.4f}',r['matches'],r['unmatched'],
            *[f'{float(r[a]):.3f}' for a in ('precision','recall','f1')],f"{100*float(r['fpr']):.4f}"])
emit('JointRows',joint)
controls=[]
for r in rows('lanl_models'):
    if r['flow']!='True':continue
    controls.append([r['name'],f"{float(r['ap']):.4f}",r['tp'],r['fp'],f"{float(r['f1']):.4f}",
                     f"{float(r['fpr'])*100:.4f}",r['delay'] or '---'])
emit('ControlRows',controls)

alg={'tgn':'TGN','gru':'GRU','graphsage':'GraphSAGE','xgboost':'XGBoost'}
family=[]
for version in ['v1','v2']:
    if family:family.append(r'\midrule')
    for m,label in alg.items():
        r=next(a for a in rows('models') if a['fixture']==version and a['method']==m)
        assert int(r['paths'])==360
        family.append([version if m=='tgn' else '',label,f"{float(r['f1']):.3f}",f"{100*float(r['fpr']):.2f}",
            f"{float(r['delay']):g}",r['detected'],r['touched'],r['exact']])
emit('FamilyRows',family)
crows=rows('context_models')
pool=[]
for m,label in [('tgn','TGN geometric mean'),('peak','TGN maximum'),('gru','GRU geometric mean'),('graphsage','GraphSAGE geometric mean'),
                ('xgboost','XGBoost geometric mean'),('shortest','Shortest mean gap'),('random','Uniform expectation')]:
    rr=[label]
    for v in ['v1','v2']:
        for group in ['host','principal']:
            r=next(a for a in crows if a['method']==('tgn' if m=='random' else m) and a['fixture']==v and a['group']==group)
            rr.append(r['exact'] if m!='random' else f"{float(r['randomExpected']):.2f}")
    if m=='random':pool.append(r'\midrule')
    pool.append(rr)
emit('ContextRows',pool)

# An individually auditable five-hop reference path, including missed events.
d=json.loads(gzip.decompress((IN/'v2.json.gz').read_bytes()))
c=next(a for a in d['cells'] if (a['method'],a['seed'],a['family'])==('tgn',42,'DCOM'))
scores=dict(zip(d['split']['DCOM'],c['scores'],strict=True))
ids=sorted([i for i in scores if d['events'][i]['pathId']=='dcom-p0005'],key=lambda i:d['events'][i]['step'])
edges=[d['events'][i] for i in ids]
hosts=[edges[0]['from']]+[e['to'] for e in edges]
cut=c['rule']['threshold']
assert len(ids)==5 and any(p['events']==ids[2:4] for p in c['paths'])
fig,a=canvas(117)
a.hlines([1,116],0,446,lw=.6,color=line)
xs=np.linspace(21,425,len(hosts))
a.text(1,102,'AuthChain v2   /   dcom-p0005',weight='bold',fontsize=8.5)
a.text(445,102,'TGN risk score  ·  elapsed time',ha='right',fontsize=8.2,color=slate)
for i,x in enumerate(xs):
    a.scatter([x],[61],s=62,lw=1.5,edgecolor=navy,facecolor='white')
    a.text(x,45,hosts[i],ha='center',color=navy,fontsize=8.5,weight='bold')
for j,e in enumerate(edges):
    x1,x2=xs[j:j+2]
    mid=(x1+x2)/2
    score=scores[ids[j]]
    ok=score>=cut
    col=teal if ok else red
    a.annotate('',(x2-5,61),(x1+5,61),arrowprops={'arrowstyle':'-|>','lw':1.7,'linestyle':'solid' if ok else (0,(3,2)),'color':col,'mutation_scale':10})
    a.text(mid,82,f'{score:.3f}',ha='center',weight='bold',fontsize=10.2,color=col)
    a.text(mid,70,'+'+str(e['time']-edges[0]['time'])+' s',ha='center',color=slate,fontsize=8.2)
a.plot([21,36],[18,18],lw=1.65,color=teal)
a.text(41,15,'Alert',fontsize=8.2)
a.plot([85,100],[18,18],lw=1.65,color=red,ls=(0,(3,2)))
a.text(105,15,'Below cutoff',fontsize=8.2)
a.plot([xs[2],xs[2],xs[4],xs[4]],[38,31,31,38],lw=1.25,color=navy)
a.text((xs[2]+xs[4])/2,15,'Returned path  /  0.783',ha='center',color=navy,fontsize=8.5,weight='bold')
save(fig,'case')

# Per-family paired counts in on-page small multiples.
fig=plt.figure(figsize=(6.2,2.25))
gr=rows('families')
for idx,v in enumerate(['v1','v2']):
    ax=fig.add_axes([.165+.495*idx,.18,.317,.63])
    fams=['DCOM','PassTheHash','SSH','WMI']
    ax.set(ylim=(-.52,3.52),xlim=(0,43),xticks=[0,10,20,30,40])
    ax.set_yticks([3,2,1,0],fams)
    ax.set_axisbelow(True)
    ax.grid(axis='x',color=line,lw=.55)
    ax.text(0,1.08,'AuthChain '+v,transform=ax.transAxes,weight='bold',fontsize=9.2)
    for j,(key,col,label) in enumerate([('detected',blue,'Any alert'),('touched',teal,'Touched'),('adjacent',red,'Correct pair')]):
        n=[int(next(r[key] for r in gr if r['fixture']==v and r['method']=='tgn' and r['family']==f)) for f in fams]
        yy=np.array([3,2,1,0])+(1-j)*.235
        ax.barh(yy,n,height=.155,color=col,label=label)
        for y,x in zip(yy,n):
            ax.text(x+.7,y,str(x),color=col,fontsize=7.2,va='center',weight='bold')
    if not idx:
        ax.legend(ncols=3,loc='lower center',bbox_to_anchor=(1.05,1.155),borderaxespad=0,handlelength=1.6,frameon=False)
save(fig,'families')
ext=[]
for site,name in [('synthetic','Synthetic'),('unraveled','Unraveled'),('rba','RBA')]:
    if ext:ext.append(r'\addlinespace[2pt]')
    for model in ['auth','joint']:
        if site == 'unraveled':
            raw = [r for r in rows('unraveled_runs') if r['scope']=='all' and r['fit'].startswith(model+'-')]
            run = [dict(r, tp=r['hits']) for r in sorted(raw,key=lambda r:r['fit'])]
            assert all(r['events']=='3448' and r['tags']=='27' and r['tp']=='0' for r in run)
        else:
            run=sorted([r for r in rows('external_runs') if (r['site'],r['model'])==(site,model)],key=lambda r:r['seed'])
        assert len(run)==3
        avg=statistics.mean(float(r['ap']) for r in run)
        ext.append([name if model=='auth' else '',model.title(),f'{avg:.6f}',*[r['tp']+' / '+r['alerts'] for r in run]])
emit('ExternalRows',ext)
jr=data('joint_examples')
selected=[]
for event_id in ['189071409','197244237']:
    case=next(r for r in jr['cases'] if r['id']==event_id)
    selected.append([event_id,jr['events'][event_id]['count'],*[f'{case[k]:.4f}' for k in ['score','noSource','noDestination','noFlow']]])
emit('ExampleRows',selected)
(OUT/'values.tex').write_text('\n'.join(tex),encoding='utf-8')
print('Checked paired TGNN ranks, replays and conditioned path totals.')
