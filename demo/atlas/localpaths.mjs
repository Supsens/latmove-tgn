// Offline investigation aid for user-supplied logons. Never infer ground truth or identity.
export function localPaths(input,cutoff,gate=false){
  const arrivals=new Map(), candidates=[];
  const chronological=input.cases.map(c=>({...input.events[c.id],score:c.score}))
    .filter(e=>e.success && e.source!==e.destination && (!gate||e.score>=cutoff))
    .sort((a,b)=>a.time-b.time||a.id.localeCompare(b.id));
  let clipped=false;
  const rank=(a,b)=>b.score-a.score||a.key.localeCompare(b.key);
  for(const edge of chronological){
    const prior=arrivals.get(edge.source)||[], tails=[];
    for(let i=prior.length-1;i>=0;i--){
      const p=prior[i];
      if(edge.time-p.time>1800)break;
      if(edge.time===p.time||p.hosts.includes(edge.destination))continue;
      if(tails.length===32){clipped=true;break;}
      tails.push(p);
    }
    const add=(ids,hosts,logSum,hits)=>({
      ids,hosts,key:ids.join("/"),logSum,hits,time:edge.time,score:Math.exp(logSum/ids.length)
    });
    const log=Math.log(Math.max(edge.score,Number.MIN_VALUE)),alert=+(edge.score>=cutoff);
    const single=add([edge.id],[edge.source,edge.destination],log,alert);
    const extensions=tails.map(p=>add([...p.ids,edge.id],[...p.hosts,edge.destination],p.logSum+log,p.hits+alert)).sort(rank);
    const list=arrivals.get(edge.destination)||[];
    for(const p of extensions){
      candidates.push(p);
      if(p.ids.length<5)list.push(p);
    }
    list.push(single);
    arrivals.set(edge.destination,list);
  }
  // Keep the longest extensions of a segment, including overlapping alternatives.
  const shorter=new Set();
  for(const p of candidates){
    for(let k=2;k<p.ids.length;k++)for(let i=0;i+k<=p.ids.length;i++)shorter.add(p.ids.slice(i,i+k).join("/"));
  }
  const maximal=candidates.filter(p=>!shorter.has(p.key)).sort(rank);
  return {rows:maximal.slice(0,10),count:maximal.length,clipped,gate};
}
function localLeads(){
  const result=L.local.leads[Number(L.gate)];
  const p=result.rows[L.lead];
  const steps=p?.ids.map(id=>L.local.cases.find(c=>c.id===id))||[];
  return `<section class="panel section" id="local-leads"><div class="row">
    <h2>Possible paths in this log</h2>
    <div class="controls">${select("local-gate","Local path filter",[[false,"All successful logins"],[true,"Alerts only"]],L.gate)}
    ${p?select("local-pick","Local path",result.rows.map((r,i)=>[i,"Path "+(i+1)+" / "+result.rows.length]),L.lead):""}</div></div>
    ${p?`<div class="local-trace">
    <div class="chain mono">${chain(p.hosts)}</div>
    <p>Geometric mean ${p.score.toFixed(5)} · ${p.hits} / ${p.ids.length} alerts · Unverified</p>
    </div>
    <div class="scroll"><table><thead><tr><th>Inspect sign-in</th><th>Time (s)</th><th>Host pair</th><th>Original risk</th><th>Decision</th></tr></thead>
    <tbody>${steps.map(c=>{const e=L.local.events[c.id];return `<tr><td><button class="link" data-local-id="${esc(c.id)}">${esc(c.id)} ${icon("ne",15)}</button></td><td>${num(e.time)}</td><td><span class="chain">${chain([e.source,e.destination])}</span></td><td>${c.score.toFixed(5)}</td><td>${c.score>=JOINT.threshold?"Alert":"Below cutoff"}</td></tr>`;}).join("")}</tbody></table></div>
    <p>Showing the first ${result.rows.length} of ${num(result.count)} candidate paths by original score. Select a sign-in to inspect it above. Export includes the selected path and the event under inspection.</p>`:`<p>No connected sequence meets this filter. A candidate requires two successful remote sign-ins on three distinct hosts, separated by 1 to 1,800 seconds.</p>`}
    ${btn("local-queue","Review all local attempts","Review all attempts "+icon("ne",16),"outline")}
    <p class="context-note">This local search links two to five steps in strict time order, without repeated hosts. It retains up to 32 compatible histories per extension and removes contained sequences. ${result.clipped?"The 32-history limit was reached. ":""}A shared host and close timing cannot establish that the same person initiated the next login. Input masking above affects only the inspected sign-in.</p>
    </section>`;
}
function localSelection(){
  const r=L.local.leads[Number(L.gate)], p=r.rows[L.lead];
  return {unverified:true,alertsOnly:r.gate,truncated:r.clipped,candidateCount:r.count,
    path:p?{geometricMean:p.score,alerts:p.hits,steps:p.ids.map(id=>({...L.local.events[id],score:L.local.cases.find(c=>c.id===id).score}))}:null};
}
