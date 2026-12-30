"""Offline capacity sensitivity for the AuthChain held-out cells. Standard library only."""
from collections import Counter, defaultdict
from pathlib import Path
import csv, gzip, hashlib, json, math, sys

EVIDENCE=Path(__file__).resolve().parent/'evidence'
RATES=(1,5,10,20)

def decoder(events,scores,alerts):
    # Never consult the truth fields here.
    order=sorted(alerts,key=lambda i:(events[i]['time'],i))
    by_start=defaultdict(list)
    for i in order:
        by_start[events[i]['from']].append(i)
    def score(path):
        return math.exp(sum(math.log(max(scores[i],1e-12)) for i in path)/len(path))
    all_paths=set()
    front=[(i,) for i in order]
    for _ in range(4):
        options=[]
        for path in front:
            last=events[path[-1]]
            seen={events[path[0]]['from'],*(events[i]['to'] for i in path)}
            for i in by_start[last['to']]:
                e=events[i]
                if e['to'] not in seen and 0<e['time']-last['time']<=1800:
                    options.append((*path,i))
        front=sorted(options,key=lambda p:(-score(p),p))[:20]
        all_paths.update(front)
    def sub(p,q):
        return len(p)<len(q) and any(q[j:j+len(p)]==p for j in range(len(q)-len(p)+1))
    return {p for p in all_paths if not any(sub(p,q) for q in all_paths)}

def replay(output):
    ledgers=[]
    groups=defaultdict(Counter)
    for version in ('v1','v2'):
        d=json.loads(gzip.decompress((EVIDENCE/(version+'.json.gz')).read_bytes()))
        events=d['events']
        hashed={k:hashlib.sha256(e['id'].encode('ascii')).hexdigest() for k,e in events.items()}
        for cell in d['cells']:
            m,f,s=(cell[k] for k in ('method','family','seed'))
            scores=dict(zip(d['split'][f],cell['scores'],strict=True))
            rule=cell['rule']
            frozen={i for i,v in scores.items() if v>rule['threshold'] or
                    (v==rule['threshold'] and rule['threshold_semantics']=='inclusive')}
            assert decoder(events,scores,frozen)=={tuple(p['events']) for p in cell['paths']}
            order=sorted(scores,key=lambda i:(-scores[i],hashed[i]))
            truth=defaultdict(list)
            for i in scores:
                if events[i]['truth']:
                    truth[events[i]['pathId']].append(i)
            assert len(truth)==30
            for rate in RATES:
                k=len(order)*rate//100
                alerts=set(order[:k])
                found=decoder(events,scores,alerts)
                union={i for p in found for i in p}
                count=Counter(alerts=k, predicted=len(found),paths=len(truth),
                              splitTies=int(scores[order[k-1]]==scores[order[k]]))
                for ref in truth.values():
                    count['anyAlert']+=int(bool(alerts.intersection(ref)))
                    count['allAlerted']+=int(alerts.issuperset(ref))
                    count['touched']+=int(bool(union.intersection(ref)))
                    count['exact']+=int(tuple(ref) in found)
                assert count['exact']<=count['allAlerted']<=count['anyAlert']
                groups[version,m,rate].update(count)
                ledgers.append(dict(fixture=version,model=m,family=f,seed=s,percent=rate,**count))
    totals=[dict(fixture=v,model=m,percent=r,**c) for (v,m,r),c in groups.items()]
    for name,rows in [('capacity_cells',ledgers),('capacity',totals)]:
        with (output/(name+'.csv')).open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
            w.writeheader()
            w.writerows(rows)
    print('Verified all 96 frozen alert-to-path sets and replayed 384 fixed-budget cells.')
if __name__=='__main__':
    dest=Path(sys.argv[1]) if len(sys.argv)>1 else EVIDENCE
    dest.mkdir(exist_ok=True,parents=True)
    replay(dest)
