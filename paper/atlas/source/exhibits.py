"""Recompute the quantitative tables and four vector figures from the supplied ledgers."""
from pathlib import Path
import csv,json,hashlib,statistics
import matplotlib as mpl
mpl.use('pdf')
import matplotlib.pyplot as plt
import numpy as np

BASE=Path(__file__).resolve().parent
IN=BASE/'evidence'
OUT=BASE/'generated'
OUT.mkdir(exist_ok=True)
def data(name):
    return json.loads((IN/(name+'.json')).read_text(encoding='utf-8'))
def rows(name):
    with (IN/(name+'.csv')).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
for n,item in data('sources').items():
    assert hashlib.sha256((IN/n).read_bytes()).hexdigest()==item['sha256'],n
tex=[]
def emit(key,items):
    tex.append('\\newcommand{\\'+key+'}{%\n'+'\n'.join(row if isinstance(row,str) else ' & '.join(map(str,row))+r' \\' for row in items)+'%\n}\n')

e=data('budget')
ranks=rows('tagged_ranks')
arm_keys=[('graph','Supervised TGNN'),('history','Matched tree'),('broad','Broader tree')]
event=[]
for m,label in arm_keys:
    cells=[]
    for k in (25,50,100,152,246,500,1000):
        cell=next(a[m] for a in e['points'] if a['k']==k)
        count=sum(int(t[m])<=k for t in ranks)
        assert count==cell['min']==cell['max']
        cells.append(count)
    event.append([label,f"{e['models'][m]['ap']:.4f}",*cells])
emit('EventRows',event)
assert len(ranks)==50 and sum(r['covered']=='True' for r in ranks)==10
assert sum(int(r['full_reviews']) for r in rows('prefix_workload'))==892
sim=rows('synthetic')
sim_values=[]
draws={}
for m,label in [('history','History'),('graph','+ TGNN scores'),('agreement','+ Agreement'),('continuity','+ Account history (continuity)')]:
    group=[r for r in sim if r['arm']==m]
    ap=statistics.mean(float(r['candidate_ap']) for r in group if r['budget']=='5')
    by_k=[]
    for k in [1,5,10,25,50]:
        g=sorted([r for r in group if int(r['budget'])==k],key=lambda r:int(r['seed']))
        assert len(g)==16 and sum(int(r['references']) for r in g)==1556
        draws[m,k]=np.array([int(r['hits']) for r in g])
        by_k.append(draws[m,k].sum())
    sim_values.append([label,f'{ap:.3f}',*by_k])
emit('SyntheticRows',sim_values)
full,local=data('full'),data('local-model')
assert full['features'][1:]==local['features']
coefs=[]
for i,label in enumerate(['Frozen continuity score','Known equal principal',r'$\log(1+\mathrm{gap\ in\ seconds})$','Intervening arrivals at relay','Intervening departures from relay','Relative gap at relay','Fraction of prior departures by second principal originating at relay','Intercept']):
    f=full['coefficients'][i] if i!=7 else full['intercept']
    l=local['coefficients'][i-1] if i!=7 else local['intercept']
    coefs.append([label,rf'\({f:.3f}\)',rf'\({l:.3f}\)' if i else '---'])
emit('CoefficientRows',coefs)
arms=[('native','Continuity'),('fitted','Full'),('local','Local'),('timing','Lookup'),('gap','Shortest gap')]
curves={(r['capture'],r['arm'],int(r['k']),int(r['cap'])):r for r in rows('curves')}
def row(a,k=5,c=1,g='replication'):
    return curves[g,a,k,c]
def hits(a,k=5,c=1,g='replication'):
    return int(row(a,k,c,g)['hits'])
cross=[]
for g,name in [('holdout','Confirmation'),('a-fast','A, fast'),('a-slow','A, slow'),('b-fast','B, fast'),('b-slow','B, slow'),('replication',r'\term{Replication}')]:
    if g in ('a-fast','replication'):cross.append(r'\midrule')
    cross.append([name,*[hits(a,g=g) for a,_ in arms]])
emit('CrossedRows',cross)
cap=[]
for a,label in arms[:3]:
    if cap: cap.append(r'\addlinespace[3pt]')
    for k in ([5,10] if a=='fitted' else [5]):
        for c in (1,0):
            r=row(a,k,c)
            cap.append([label if c and k==5 else '', 'One' if c else 'Repeats',k,*[r[n] for n in ('reviews','routes','ceiling','hits')]])
emit('CapRows',cap)
rpc={(r['shard'],r['arm']):r for r in rows('transfer') if r['cap']=='1' and r['k']=='5'}
ties={(r['capture'],r['arm']):r for r in rows('ties')}
transfer=[]
for a,name in arms:
    tr=[name]
    for shard in ['0','12']:
        rr=rpc[shard,a]
        t=ties['rpc-'+shard,a]
        assert rr['hits']==t['hits']
        span=t['minimum']+('--'+t['maximum'] if t['maximum']!=t['minimum'] else '')
        tr.extend([rr['represented'],rr['hits'],span])
    transfer.append(tr)
emit('TransferRows',transfer)
(OUT/'values.tex').write_text('\n'.join(tex),encoding='utf-8')
for a,_ in arms:
    for k in range(1,11):
        for c in (1,0):
            r=row(a,k,c)
            assert int(r['hits'])==sum(hits(a,k,c,g) for g in ['a-fast','b-fast','a-slow','b-slow'])
            assert int(r['hits'])<=int(r['ceiling'])<=int(r['refs'])
            assert int(r['reviews'])==sum(int(r[key]) for key in ['hits','mixedWorkflows','oneSingle','twoSingles'])
# Conditional upper bound when the chosen representatives cannot be changed.
blocks=rows('blocks')
for a,expected in [('fitted',206),('native',121),('local',204)]:
    rec=[r for r in blocks if r['capture']!='holdout' and r['arm']==a and r['k']=='5' and r['cap']=='1']
    assert len(rec)==48
    assert sum(min(5,int(r['represented'])) for r in rec)==expected
    assert sum(int(r['hits']) for r in rec)==hits(a)
assert [hits(a) for a,_ in arms]==[40,91,92,55,0]
assert [int(rpc[s,'gap']['hits']) for s in ['0','12']]==[41,32]

navy='#172C40'
slate='#435970'
teal='#00675F'
red='#A64523'
line='#CCDADE'
blue='#3566A2'
mpl.rcParams.update({'font.family':'DejaVu Sans','font.size':8.5,'pdf.fonttype':42,
        'text.color':navy,'axes.labelcolor':slate,'xtick.color':slate,'ytick.color':slate,'axes.edgecolor':line,
        'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,
        'xtick.major.size':0,'ytick.major.size':0,'axes.labelpad':4,'axes.linewidth':.7})
def save(fig,name):
    fig.savefig(OUT/(name+'.pdf'),metadata={'CreationDate':None,'ModDate':None})
    plt.close(fig)
def canvas(height):
    fig=plt.figure(figsize=(6.20,height/72))
    a=fig.add_axes([0,0,1,1])
    a.set(xlim=(0,446),ylim=(0,height))
    a.set_axis_off()
    return fig,a

# The motivating example. All three labels and both scores come from the records.
ex=data('example')
first,alt,end=sorted(ex['passive']['rows'],key=lambda r:r['timestamp_ns'])
truth={r['event_id']:r['transaction_id'] for r in ex['receipts']['rows']}
assert truth[first['event_id']]==truth[end['event_id']]!=truth[alt['event_id']]
assert ex['queues']['rows'][0]['first_event_id']==alt['event_id']
assert ex['queues']['rows'][0]['rank']=='5'
fig,ax=canvas(103)
ax.hlines([1,102],0,446,lw=.6,color=line)
for y,evt,desc,col in [(75,first,'Receipt match',teal),(27,alt,'Rank 5 in queue',red)]:
    r=next(r for r in ex['candidates']['rows'] if r['first_event_id']==evt['event_id'])
    ax.text(1,y+6,'Fulfillment → Catalog',weight='bold',fontsize=9)
    ax.text(1,y-8,evt['event_id'][:8]+'  /  '+evt['principal'],fontsize=8,color=slate)
    ax.plot(121,y,marker='o' if evt is first else 's',color=col,ms=5.2)
    ax.annotate('',(333,52),(121,y),arrowprops={'arrowstyle':'-|>','lw':1.6,'linestyle':'solid' if evt is first else (0,(3,2)),'color':col,'connectionstyle':'angle,angleA=0,angleB='+str(-35 if evt is first else 35)+',rad=8'})
    ax.text(130,y+6,desc,color=col,weight='bold',fontsize=8.7)
    ax.text(130,y-12,f"{int(r['gap_ns'])/1e6:.3f} ms    /    score {float(r['model_score']):.3f}",color=slate,fontsize=8.1)
ax.text(341,58,'Catalog → Orders',weight='bold',fontsize=9)
ax.text(341,44,end['event_id'][:8]+'  /  '+end['principal'],fontsize=7.9,color=slate)
save(fig,'example')

fig=plt.figure(figsize=(6.20,1.94))
ax=fig.add_axes([.18,.245,.753,.59])
ax.set_xscale('log')
ax.set(xlim=(.8,100000),ylim=(-.57,2.55))
ax.set_xticks([1,10,100,1000,10000,100000],['1','10','100','1,000','10,000','100,000'])
ax.minorticks_off()
ax.set_yticks([2,1,0],['Joint 42','Joint 43','Joint 44'])
ax.grid(axis='x',color=line,lw=.5)
ax.axvline(100,ls='--',lw=1,color=navy)
ax.text(100,2.63,'100',ha='center',fontsize=7.7)
for i,m in enumerate(["joint-42","joint-43","joint-44"]):
    y=2-i
    ax.axhline(y,lw=.6,color=line,zorder=1)
    for j,(cov,col,label) in enumerate([(False,'#748C9C','No eligible predecessor'),(True,teal,'Eligible predecessor')]):
        x=sorted(int(t[m]) for t in rows("paired_ranks") if (t['covered']=='True')==cov)
        ax.scatter(x,[y+(-.145 if cov else .145)]*len(x),marker='D' if cov else '|',s=13 if cov else 32,color=col,
                   label=label if i==0 else None,lw=.8 if cov else 1.1,zorder=3)
ax.legend(ncols=2,frameon=False,loc='lower center',bbox_to_anchor=(.42,1.14),handlelength=1.2,borderaxespad=0)
ax.set_xlabel('Rank among 250,050 test events (log scale)')
save(fig,'ranks')

fig=plt.figure(figsize=(6.20,1.59))
ax=fig.add_axes([.128,.193,.866,.757])
arr=np.vstack([draws['continuity',k]-draws['agreement',k] for k in [1,5,10,25,50]])
for i in range(5):
    for j in range(16):
        v=arr[i,j]
        color=(teal if v>0 else red if v<0 else '#EBF0F2')
        alpha=.40+abs(v)/25 if v>0 else .5+.14*abs(v) if v<0 else 1
        ax.add_patch(plt.Rectangle((j-.475,i-.46),.95,.92,facecolor=color,alpha=alpha,linewidth=0))
        ax.text(j,i,f'{v:+d}' if v else '0',ha='center',va='center',fontsize=8,
                color='white' if (v>=8 or v<=-2) else navy,weight='bold' if v else 'normal')
ax.set(xlim=(-.5,15.5),ylim=(4.5,-.5))
ax.set_yticks(list(range(5)),['1','5','10','25','50'])
ax.set_xticks([0,3,6,9,12,15],['2036','2039','2042','2045','2048','2051'])
ax.set_ylabel('Reviews')
ax.spines['bottom'].set_visible(False)
save(fig,'draws')

fig=plt.figure(figsize=(6.20,2.14))
left=fig.add_axes([.075,.216,.515,.628])
right=fig.add_axes([.71,.216,.276,.628])
ks=range(1,11)
for a in [left,right]:
    a.set(xlim=(.55,10.45),xticks=[1,3,5,7,10])
    a.set_axisbelow(True)
    a.grid(axis='y',color=line,lw=.55)
    a.set_xlabel('Reviews per block')
for model,label,col,marker,style in [('fitted','Full',navy,'o','-'),('local','Local',teal,'x','--'),('timing','Lookup',blue,'s','-'),('native','Continuity',red,'^','-')]:
    left.plot(ks,[hits(model,k) for k in ks],color=col,ms=4.7 if model=='local' else 3.7,
              marker=marker,mfc='white',lw=1.32,label=label,ls=style,markeredgewidth=1.05)
left.set(ylim=(0,170),yticks=[0,40,80,120,160])
left.legend(ncols=4,frameon=False,loc='lower left',bbox_to_anchor=(-.04,1.02),columnspacing=.76,handlelength=1.3,handletextpad=.34,borderaxespad=0,fontsize=7.7)
diff=[hits('fitted',k)-hits('local',k) for k in ks]
right.bar(ks,diff,width=.68,color=[teal if d>0 else red for d in diff])
right.set(ylim=(-3.3,2.6),yticks=[-3,-2,-1,0,1,2])
right.axhline(0,color=slate,lw=.7)
right.text(.5,1.09,'Full minus local',transform=right.transAxes,ha='center',weight='bold')
save(fig,'budget')
print('Verified inputs and rebuilt six sets of table rows and four figures.')

