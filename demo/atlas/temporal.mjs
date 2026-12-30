// Browser forward pass for the released PyTorch checkpoint. No labels as model inputs.
export function graphScore(model,event,histories,events,masked="") {
  const category=(names,s)=>[null,...names].map((_,i)=>Number(i===names.indexOf(s.trim().toLowerCase())+1));
  const vector=e=>[
    ...category(model.auth,e.auth),...category(model.logon,e.logon),+!e.success,+(e.source===e.destination),
    ...(masked==="noFlow"?[0,0,0,0]:[Math.log1p(e.count)/5,Math.log1p(e.bytes)/15,e.tcp,e.udp])
  ].map(Math.fround);
  const slots=histories.map((past,side)=>{
    if(masked===(side?"noDestination":"noSource"))return [];
    return past.map(prior=>{
      const e=events[prior.id];
      if(e.time>=event.time)throw Error("A history event must be strictly earlier.");
      return [...vector(e),prior.role,Math.fround(Math.log1p(event.time-e.time)/Math.log1p(86400))];
    });
  });
  return evaluateMessages(model,vector(event),slots);
}
function evaluateMessages(model,x,slots) {
  const layer=(x,name,activation=true)=>{
    const mat=model.weights[name+".weight"],bias=model.weights[name+".bias"];
    return mat.map((row,i)=>{
      let z=bias[i];
      for(let j=0;j<row.length;j++)z+=x[j]*row[j];
      return Math.fround(activation?Math.max(z,0):z);
    });
  };
  const pools=slots.map(past=>{
    const pool=Array(32).fill(0);
    for(const v of past) {
      const m=layer(layer(v,"message.0"),"message.2");
      m.forEach((value,j)=>pool[j]=Math.fround(pool[j]+value/4));
    }
    return pool;
  });
  const logit=layer(layer([...x,...pools.flat()],"head.0"),"head.2",false)[0];
  return 1/(1+Math.exp(-logit));
}
// Hybrid message replays preserve every occupied slot and vary one channel.
export function crossAge(model,target,scope,useOther,useAge) {
  const vector=([auth,logon,fail,loop])=>{
    const x=Array(31).fill(0);
    x[auth]=1;x[14+logon]=1;x[25]=fail;x[26]=loop;
    return x;
  };
  const base=useOther?target.omit:target.full;
  const donor=useAge?target.omit:target.full;
  const slots=base.map((side,j)=>side.map(([,role,age,...v],k)=>{
    const change=scope==="both"||scope===(j===0?"source":"destination");
    const time=change&&donor[j][k]?donor[j][k][2]:age;
    return [...vector(v),role,Math.fround(Math.log1p(time)/Math.log1p(86400))];
  }));
  return evaluateMessages(model,vector(target.current),slots);
}
export function simulate(model,text) {
  const lines=text.split(/\r?\n/).filter(l=>l.trim());
  if(!lines.length||lines.length>2048)throw Error("Use 1 to 2,048 records.");
  const records=lines.map((s,i)=>{
    const fail=msg=>{throw Error("Record "+(i+1)+" — "+msg);};
    let r;
    try{r=JSON.parse(s);}catch{fail("invalid JSON.");}
    if(!r||!["auth","flow"].includes(r.kind))fail("kind must be auth or flow.");
    const auth=r.kind==="auth";
    const fields=auth?"auth,destination,kind,logon,source,success,time":"bytes,destination,end,kind,protocol,source";
    if(Object.keys(r).sort().join()!==fields)fail("use the exact fields shown for "+r.kind+".");
    for(const key of ["source","destination",...(auth?["auth","logon"]:["protocol"])]) {
      if(typeof r[key]!=="string" || !/^[\x20-\x7e]{1,80}$/.test(r[key]) || !r[key].trim())fail("use a printable ASCII alias for "+key+".");
    }
    const t=auth?r.time:r.end;
    if(!Number.isSafeInteger(t)||t<0)fail("use whole nonnegative seconds.");
    if(auth && typeof r.success!=="boolean")fail("success must be true or false.");
    if(!auth && (!Number.isSafeInteger(r.bytes)||r.bytes<0||r.bytes>1e12))fail("invalid byte count.");
    return {...r,id:"local-"+String(i+1).padStart(4,"0"),t};
  }).sort((a,b)=>a.t-b.t);
  const events=Object.create(null), cases=[], history=new Map(), flows=records.filter(r=>r.kind==="flow");
  const auth=records.filter(r=>r.kind==="auth");
  if(!auth.length)throw Error("Include at least one authentication event.");
  const index=(names,v)=>names.indexOf(v.trim().toLowerCase())+1;
  for(let i=0;i<auth.length;) {
    const pending=new Map(),time=auth[i].time;
    while(i<auth.length&&auth[i].time===time) {
      const e=auth[i++], self=e.source===e.destination;
      const matching=flows.filter(f=>f.end>=time-1800&&f.end<time&&f.source===e.source&&f.destination===e.destination);
      const fraction=(name,no)=>matching.filter(f=>[name,no].includes(f.protocol.trim().toLowerCase())).length/Math.max(matching.length,1);
      events[e.id]={...e,count:matching.length,bytes:matching.reduce((total,f)=>total+f.bytes,0),tcp:fraction("tcp","6"),udp:fraction("udp","17")};
      const prior=[e.source,e.destination].map(h=>(history.get(h)||[]).map(({id,role})=>({id,role})));
      const score=graphScore(model,events[e.id],prior,events);
      cases.push({id:e.id,tagged:null,history:prior,score});
      for(const [host,role] of self?[[e.source,0]]:[[e.source,1],[e.destination,-1]]) {
        const list=pending.get(host)||[];
        list.push({id:e.id,role,key:[index(model.auth,e.auth),index(model.logon,e.logon),+!e.success,+self,role]});
        pending.set(host,list);
      }
    }
    for(const [host,rows] of pending){
      rows.sort((a,b)=>{for(let j=0;j<a.key.length;j++){const d=a.key[j]-b.key[j];if(d)return d;}return 0;});
      history.set(host,[...(history.get(host)||[]),...rows].slice(-4));
    }
  }
  return {cases:cases.sort((a,b)=>b.score-a.score),events};
}
