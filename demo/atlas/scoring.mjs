// Native-time browser implementation of scripts/observed_path_fit.py.
// Index by elapsed integer nanoseconds, never by floating point epoch time.
const missing = new Set(["", "?", "-", "unknown", "none", "null", "n/a"]);
function account(value) {
  const key = (value ?? "").trim().toLowerCase();
  if (missing.has(key)) return null;
  const slash = key.indexOf("\\"), at = key.lastIndexOf("@");
  if (slash < 0 && at < 0) return key;
  const user = slash >= 0 ? key.slice(slash+1) : key.slice(0,at);
  const domain = slash >= 0 ? key.slice(0,slash) : key.slice(at+1);
  return missing.has(user.trim()) || missing.has(domain.trim()) ? null : user+"@"+domain;
}
const ascending = (a,b) => a-b;
const compareIds = (a,b) => a<b ? -1 : a>b ? 1 : 0;
const remote = e => e.outcome === "success" && e.from !== e.to;
function median(times) {
  const diffs = times.slice(1).map((t,i)=>t-times[i]).sort(ascending);
  const mid = Math.floor(diffs.length/2);
  if (!mid) return diffs[0] || 0;
  return diffs.length%2 ? diffs[mid] : (diffs[mid-1]+diffs[mid])/2;
}
export function featureExtractor(events) {
  const origin = events.reduce((t,e) => BigInt(e.time)<t ? BigInt(e.time) : t, BigInt(events[0].time));
  const times = events.map(e=>Number(BigInt(e.time)-origin));
  const users = events.map(e=>account(e.principal));
  const history = events.map((e,i)=>({ ...e, t:times[i], user:users[i] }))
    .filter(remote).sort((a,b)=>a.t-b.t);
  return function extract(a,b) {
    const start = times[a], end = times[b], host = events[b].from, u = users[b];
    if (events[a].to !== host || end <= start) throw Error("Invalid relay order.");
    let inbound=0, outbound=0, total=0, share=0;
    const recent = [];
    for (const e of history) {
      if (e.t >= end) break;
      if (u && e.user === u) { total++; if (host === e.from) share++; }
      if (host !== e.from && host !== e.to) continue;
      if (recent.at(-1) !== e.t) recent.push(e.t);
      if (e.t > start) { if (host === e.to) inbound++; else outbound++; }
    }
    const typical = median(recent.slice(-9)), gap=end-start;
    return [Number(!!u && u===users[a]), Math.log1p(gap/1e9), inbound, outbound,
            typical ? gap/typical : 0, total ? share/total : 0];
  };
}
export function explain(model, values) {
  if(values.length!==model.features.length) throw Error("Unexpected model dimensions.");
  const effects = values.map((x,i)=>(x-model.mean[i])/model.scale[i]*model.coefficients[i]);
  const z = effects.reduce((s,v)=>s+v,0)+model.intercept;
  return {values, effects, z, score:1/(1+Math.exp(-z))};
}
const passiveFields = "authentication_type,block_id,destination_host,event_id,outcome,principal,source_host,timestamp_ns";
export function parseLog(text) {
  const lines=text.split(/\r?\n/).filter(s=>s.trim());
  if(lines.length<2 || lines.length>512) throw Error("Choose a single block with 2 to 512 events.");
  const ids=new Set();
  let blockId;
  const events=lines.map((line,i)=>{
    const fail=(reason)=>{throw Error("Record "+(i+1)+" — "+reason);};
    if(line.length>4096) fail("record exceeds 4,096 characters.");
    // Accept quoted or bare decimal timestamps. Protect integers before JSON.parse.
    let row;
    try {row=JSON.parse(line.replace(/("timestamp_ns"\s*:\s*)(\d+)(?=\s*[,}])/g,'$1"$2"'));}
    catch {fail("invalid JSON object.");}
    if (!row || Object.keys(row).sort().join()!==passiveFields) fail("use the eight passive fields in the example.");
    if(!Number.isSafeInteger(row.block_id)||row.block_id<0) fail("block_id must be a nonnegative integer.");
    blockId ??= row.block_id;
    if(row.block_id!==blockId) fail("all records must have one block_id.");
    if(typeof row.timestamp_ns!=="string"||!/^\d{1,19}$/.test(row.timestamp_ns)||BigInt(row.timestamp_ns)>=2n**63n)
      fail("timestamp_ns must be a nonnegative 64-bit integer.");
    for (const k of ["event_id","source_host","destination_host","authentication_type","principal"]) {
      if(k==="principal" && row[k]===null) continue;
      if(typeof row[k]!=="string"||!row[k].trim()||!/^[\x20-\x7E]{1,128}$/.test(row[k])) fail("use a printable ASCII alias for "+k+" (1–128 characters).");
    }
    if(!["success","failure"].includes(row.outcome)) fail("outcome must be success or failure.");
    if(ids.has(row.event_id)) fail("event_id must be unique.");
    ids.add(row.event_id);
    return {id:row.event_id,time:row.timestamp_ns,from:row.source_host,to:row.destination_host,
      principal:row.principal,auth:row.authentication_type,outcome:row.outcome};
  }).sort((a,b)=>Number(BigInt(a.time)-BigInt(b.time)));
  if(BigInt(events.at(-1).time)-BigInt(events[0].time)>86400000000000n) throw Error("A single input block spans at most 24 hours.");
  return {id:blockId,events};
}
async function hashList(values) {
  const bytes=new TextEncoder().encode(JSON.stringify(values));
  const buf=await crypto.subtle.digest("SHA-256",bytes);
  return Array.from(new Uint8Array(buf), b=>b.toString(16).padStart(2,"0")).join("");
}
export function route(events,pair) {
  return [events[pair.a].from,events[pair.a].to,events[pair.b].to];
}
export function ranked(events,pairs,arm) {
  const sign = arm==="gap" ? 1 : -1;
  const all=[...pairs].sort((p,q)=>sign*(p.scores[arm]-q.scores[arm]) || compareIds(p.id,q.id));
  const routes=new Set();
  all.forEach((p,i)=>{
    const key=JSON.stringify(route(events,p));
    const rank=routes.has(key) ? null : routes.size+1;
    routes.add(key);
    p.ranks[arm]=[rank,i+1];
  });
}
// Match the saved proposal policy, including its 32-predecessor limit and
// three layers of site-scoped identifier hashing. No receipt fields enter here.
export async function scoreBlock(block,model) {
  const {events}=block, site="observed-auth", features=featureExtractor(events);
  const ids=await Promise.all(events.map(async e=>hashList([site,await hashList([site,e.id])])));
  const pairs=[];
  for (const [b,end] of events.entries()) {
    if(!remote(end)) continue;
    const choices=[];
    for (const [a,start] of events.entries()) {
      if(!remote(start) || start.to!==end.from || start.from===end.to) continue;
      const gapNs=Number(BigInt(end.time)-BigInt(start.time));
      if(gapNs>0 && gapNs<=86400000000000) choices.push({a,b,gapNs});
    }
    choices.sort((p,q)=>p.gapNs-q.gapNs || compareIds(ids[p.a],ids[q.a]));
    for (const p of choices.slice(0,32)) {
      const local=explain(model,features(p.a,p.b)).score;
      pairs.push({...p,truth:null,ranks:{},scores:{local,gap:p.gapNs}});
    }
  }
  if(!pairs.length) throw Error("No eligible pair. Two successful sign-ins must connect three distinct hosts in time order.");
  for(let i=0;i<pairs.length;i+=256) {
    await Promise.all(pairs.slice(i,i+256).map(async p=>{p.id=await hashList([ids[p.a],ids[p.b]]);}));
  }
  for(const arm of ["local","gap"]) ranked(events,pairs,arm);
  return {...block,pairs,candidates:pairs.length};
}
