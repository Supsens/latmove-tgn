// Offline candidate construction. No reference labels are read here.
// A candidate is a simple directed path of 2–5 attempts, with gaps in (0, 1800].
const relayMatch=(a,b)=>a.protocol===b.protocol&&a.logon===b.logon;
const accountMatch=(a,b)=>Boolean(a.principal)&&a.principal===b.principal;
const relayCompare=(a,b)=>a<b?-1:a>b?1:0;
const relaySum=values=>{
  let s=0,r=0;
  for(const x of values){
    const t=s+x;
    r+=Math.abs(s)>=Math.abs(x)?s-t+x:x-t+s;
    s=t;
  }
  return s+r;
};
const relayMean=values=>relaySum(values)/values.length;
export async function buildInventory(input,local=false,logTable=[]){
  // Pinned elementary-function values keep candidate ties identical between JS
  // and the research run, including differences of one double-precision ULP.
  const logOne=x=>logTable[x]??Math.log1p(x);
  const pairs=Object.entries(input).filter(([,e])=>e.from!==e.to);
  const keys=pairs.map(([k])=>local?k:Number(k)),incoming=new Map(),outgoing=new Map();
  const ids=[],before=new Map(),after=new Map(),paths=[];
  function add(index,h,i){
    if(!index.has(h))index.set(h,[]);
    index.get(h).push(i);
  }
  for(const i of keys){
    const e=input[i];
    add(incoming,e.to,i);
    add(outgoing,e.from,i);
    ids.push(i);
  }
  let joins=0,work=0;
  const limit=()=>{throw Error("This input has too many possible chains for an exhaustive browser search. Try a shorter interval or fewer hosts.");};
  for(const i of ids){
    const a=input[i];
    const left=(incoming.get(a.from)||[]).filter(k=>input[k].time<a.time&&input[k].time>=a.time-1800);
    const right=(outgoing.get(a.to)||[]).filter(k=>input[k].time>a.time&&input[k].time<=a.time+1800);
    joins+=right.length;
    if(joins>50000)limit();
    before.set(i,left);
    after.set(i,right);
  }
  const extend=(steps,hosts)=>{
    const head=steps[0],tail=steps.at(-1);
    if(steps.length>1){
      if(paths.length===20000)limit();
      const observations=steps.map(i=>input[i]);
      const gaps=[],competition=[],types=[],accounts=[];
      for(let n=1;n<steps.length;n++){
        const i=steps[n-1],j=steps[n],a=input[i],b=input[j];
        let between=0;
        for(const k of after.get(i))if(input[k].time<b.time)between++;
        for(const k of before.get(j))if(input[k].time>a.time)between++;
        work+=after.get(i).length+before.get(j).length;
        gaps.push(logOne(b.time-a.time));
        competition.push(logOne(between));
        types.push(+relayMatch(a,b));
        accounts.push(+accountMatch(a,b));
      }
      work+=before.get(head).length+after.get(tail).length;
      if(work>4000000)limit();
      const ends=[
        ...before.get(head).filter(k=>!hosts.includes(input[k].from)).map(k=>[input[k],input[head]]),
        ...after.get(tail).filter(k=>!hosts.includes(input[k].to)).map(k=>[input[tail],input[k]])
      ];
      const features={
        log_gap:relayMean(gaps),log_relay_competition:relayMean(competition),
        log_extensions:logOne(ends.length),same_types:relayMean(types),
        log_type_extensions:logOne(ends.filter(([a,b])=>relayMatch(a,b)).length),
        same_account:relayMean(accounts),
        log_account_extensions:logOne(ends.filter(([a,b])=>accountMatch(a,b)).length)
      };
      paths.push({
        steps,hosts,features,seconds:input[tail].time-input[head].time,key:steps.join("/"),
        short:steps.length<=3&&observations.every(e=>e.success)
      });
    }
    if(steps.length>=5)return;
    for(const i of after.get(tail)){
      const next=input[i].to;
      if(!hosts.includes(next))extend([...steps,i],[...hosts,next]);
    }
  };
  for(const i of ids)extend([i],[input[i].from,input[i].to]);
  // A passive digest, fixed before labels, decides score ties. Locally duplicated
  // observations are finally ordered by their original input rows.
  const encoder=new TextEncoder();
  for(let i=0;i<paths.length;i+=128){
    await Promise.all(paths.slice(i,i+128).map(async p=>{
      const body=p.steps.map(k=>{
        const e=input[k];
        return [e.time,e.from,e.to,e.protocol,e.logon];
      });
      const bytes=await crypto.subtle.digest("SHA-256",encoder.encode(JSON.stringify(body)));
      p.digest=Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
    }));
  }
  return paths.sort((a,b)=>relayCompare(a.digest,b.digest)||relayCompare(a.key,b.key));
}
export function linkScore(path,run,method){
  const model=run.models[method];
  const risk=path.steps.map(i=>run.scores[i]);
  const x={...path.features,peak_risk:Math.max(...risk),mean_log_risk:relayMean(risk.map(s=>Math.log(Math.max(1e-12,s))))};
  const gap=path.seconds/(path.steps.length-1),closed=x.same_types===1&&x.log_type_extensions===0;
  const group={types_gap:+(x.same_types<1),account_gap:+(x.same_account<1),closed_types_gap:closed?0:x.same_types===1?1:2}[method]??0;
  const contributions={};
  let value;
  if(model){
    for(const [k,b] of Object.entries(model.terms)){
      contributions[k]=b.weight*((x[k]-b.mean)/b.scale);
    }
    value=model.intercept+relaySum(Object.values(contributions));
  }else if(method==="peak")value=x.peak_risk;
  else if(method==="geometric")value=x.mean_log_risk;
  else value=-gap;
  return {path,features:x,group,contributions,value,gap,closed};
}
export function rankLinks(items,run,method,short=false){
  const rows=items.filter(p=>!short||p.short).map(p=>linkScore(p,run,method));
  rows.sort((a,b)=>a.group-b.group||b.value-a.value);
  rows.forEach((r,i)=>r.rank=i+1);
  return rows;
}
export function readQueue(rows,run,budget=20,edges=false){
  const truth=new Map(run.references.map(ref=>[ref.events.join("/"),ref]));
  const queue=[];
  let positions=0,exact=0,alerts=0,quiet=0;
  for(const r of rows){
    const p=r.path;
    if(edges?positions+p.steps.length>budget:queue.length>=budget)break;
    positions+=p.steps.length;
    const hits=p.steps.filter(i=>run.scores[i]>run.threshold||(run.inclusive&&run.scores[i]===run.threshold)).length;
    alerts+=hits;
    const match=truth.get(p.key);
    if(match){exact++;if(!hits)quiet++;}
    queue.push({...r,hits,match});
  }
  return {queue,positions,exact,alerts,quiet};
}
