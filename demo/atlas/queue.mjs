// Mixed-stream review. The scorer receives observed fields only. Labels are
// joined after ranking, and are always absent for a user's own records.
const Q={future:null,fixture:"v2",seed:42,method:"linkage_tgn",scope:"all",cost:"20",pick:0,blind:false};
const qDecisions=new Map(),qInventory=new Map(),qRanking=new Map();
const qMethods={
  linkage_tgn:"Linkage + TGN",linkage:"Linkage only",structural:"Structure only",
  closed_types_gap:"Type boundaries",gap:"Shortest gap",peak:"Peak risk",
  geometric:"Mean log risk",types_gap:"Type continuity",account_gap:"Account continuity",
  account:"Account linkage",account_tgn:"Account linkage + TGN"
};
const qLabels={
  log_gap:"Time between steps",log_relay_competition:"Other relay traffic",
  log_extensions:"Possible extensions",same_types:"Matching sign-in types",
  log_type_extensions:"Same-type extensions",same_account:"Matching accounts",
  log_account_extensions:"Same-account extensions",peak_risk:"Peak event risk",
  mean_log_risk:"Mean log risk"
};
const qBudgets=[["5","5 paths"],["10","10 paths"],["20","20 paths"],["40","40 paths"],["80","80 paths"],["edges","80 step reads"]];
const qAdmit=(run,i)=>run.scores[i]>run.threshold||(run.inclusive&&run.scores[i]===run.threshold);
const qKey=p=>(Q.future||Q.fixture)+"|"+p.key;
const qVisible=()=>Q.fixture!=="local"&&!Q.blind;
function allowedRules(){
  if(onFuture())return futureMethods.map(m=>[m,qMethods[m]]);
  return Object.entries(qMethods).filter(([m])=>Q.fixture!=="local"||["linkage","structural","gap","types_gap","closed_types_gap"].includes(m));
}
function passiveEvents(events){
  return Object.fromEntries(Object.entries(events).map(([k,e])=>[k,{time:e.time,from:e.from,to:e.to,protocol:e.protocol,logon:e.logon,principal:e.principal,success:e.success}]));
}
async function prepareQueues(){
  for(const [id,f] of Object.entries(DECODE.fixtures)){
    qInventory.set(id,await buildInventory(passiveEvents(f.events),false,LOGS));
  }
}
function clearQueueInput(){
  qInventory.delete("local");
  for(const key of qDecisions.keys())if(key.startsWith("local|"))qDecisions.delete(key);
  qRanking.clear();
  if(Q.fixture==="local")Object.assign(Q,{fixture:"v2",pick:0,method:"linkage_tgn"});
}
async function prepareQueueInput(local){
  const e=Object.fromEntries(local.cases.map(c=>{
    const a=local.events[c.id];
    return [c.id,{id:c.id,time:a.time,from:a.source,to:a.destination,protocol:a.auth.trim().toLowerCase(),logon:a.logon.trim().toLowerCase(),success:a.success}];
  }));
  local.queueEvents=e;
  try{return await buildInventory(e,true,LOGS);}
  catch(error){local.queueError=error.message;return [];}
}
function reviewState(){
  if(Q.fixture==="local"&&!L.local)Q.fixture="v2";
  const local=Q.fixture==="local";
  const example=onFuture()?loadedFuture:DECODE.fixtures[Q.fixture];
  const run=local?{references:[],models:DECODE.fixtures.v2.runs[42].models,
    scores:Object.fromEntries(L.local.cases.map(c=>[c.id,c.score])),
    threshold:L.local.decision?.threshold??JOINT.threshold,inclusive:L.local.decision?.inclusive??true
  }:example.runs[Q.seed];
  const events=local?L.local.queueEvents:example.events;
  const short=Q.scope==="short",edges=Q.cost==="edges",limit=edges?80:Number(Q.cost);
  const items=qInventory.get(onFuture()?"future":Q.fixture);
  if(!allowedRules().some(([key])=>key===Q.method))Q.method="linkage";
  const ranked=m=>{
    const cacheKey=[Q.future||Q.fixture,Q.seed,Q.scope,m].join(".");
    if(!qRanking.has(cacheKey)){
      if(qRanking.size>=4)qRanking.delete(qRanking.keys().next().value);
      qRanking.set(cacheKey,rankLinks(items,run,m,short));
    }
    return qRanking.get(cacheKey);
  };
  const selected=ranked(Q.method),result=readQueue(selected,run,limit,edges);
  const references=run.references.filter(r=>!short||r.short);
  Q.pick=Math.max(0,Math.min(result.queue.length-1,Q.pick));
  const current=result.queue[Q.pick];
  const reviewed=result.queue.filter(a=>qDecisions.has(qKey(a.path))).length;
  return {...result,current,reviewed,local,events,run,ranked,limit,edges,selected,references};
}
function qDescription(r){
  if(Q.method==="gap")return "Shortest mean gap first";
  if(Q.method==="closed_types_gap")return r.closed?"Consistent types and no matching extension":"Type continuity and mean gap";
  if(Q.method==="types_gap")return "Matching sign-in types first";
  if(Q.method==="account_gap")return "Matching accounts first";
  return Q.method==="peak"?"Highest individual risk":"Geometric mean risk";
}
function qEffects(r,model){
  if(!model)return `<div class="q-method"><b>${qDescription(r)}</b><span>${["peak","geometric"].includes(Q.method)?(Q.method==="peak"?r.value:Math.exp(r.value)).toFixed(5):r.gap.toFixed(1)+" s mean gap"}</span></div>`;
  const effects=Object.entries(r.contributions);
  const max=Math.max(1,...effects.map(([,v])=>Math.abs(v)));
  return `<div class="q-factors"><div class="row"><h3>What set the rank?</h3><span>Margin <b>${r.value.toFixed(3)}</b></span></div>
    ${effects.map(([key,v])=>`<div class="q-term"><span>${qLabels[key]}</span><i><b style="${v<0?"right":"left"}:50%;width:${Math.abs(v)/max*50}%" class="${v<0?"lower":"raise"}"></b></i><strong>${v<0?"−":"+"}${Math.abs(v).toFixed(2)}</strong></div>`).join("")}
    <details><summary>Calculation and raw inputs</summary>
    <p>The intercept is ${model.intercept.toFixed(4)}. Add the weighted, standardized inputs to get the margin. Positive terms raise this ranking score. The margin is uncalibrated.</p>
    <div class="scroll"><table><thead><tr><th>Input</th><th>Value</th><th>Mean</th><th>Scale</th><th>Weight</th></tr></thead>
    <tbody>${effects.map(([k])=>{const b=model.terms[k];return `<tr><th>${qLabels[k]}</th><td>${r.features[k].toFixed(4)}</td><td>${b.mean.toFixed(4)}</td><td>${b.scale.toFixed(4)}</td><td>${b.weight.toFixed(4)}</td></tr>`;}).join("")}</tbody></table></div>
    <p>Gaps and counts use log(1 + x). Multiple gaps and relay counts are averaged after transformation. Boundary counts consider time-compatible extensions with a new host. Matching types require the same authentication and logon categories.</p></details></div>`;
}
function qTruth(a,local){
  if(local)return "Unverified";
  if(Q.blind)return qDecisions.get(qKey(a.path))||"Hidden";
  return a.match?"Exact":"No match";
}
function qInspector(state){
  const {current:r,events,run,local}=state;
  if(!r)return `<div class="q-empty"><h2>No eligible path</h2><p>${esc(local&&L.local.queueError||"No remote chain satisfies these constraints. Try the full scope or load another set of sign-ins.")}</p></div>`;
  const p=r.path,first=events[p.steps[0]],d=qDecisions.get(qKey(p));
  const truth=qVisible()?(r.match?esc(r.match.id):"No exact reference"):(local?"Unverified input":"Reference hidden");
  return `<div class="q-hero">
    <div class="row"><h2>Candidate ${pad(r.rank)}</h2><span class="mono">${truth}</span></div>
    <div class="q-route mono">${chain(p.hosts)}</div>
    <div class="q-info">${p.steps.length} steps <i></i> ${num(p.seconds)} s elapsed <i></i> ${r.hits} event alert${r.hits===1?"":"s"}</div>
    </div>
    <div class="q-detail">
      <div class="q-timeline">${p.steps.map(i=>{
        const e=events[i],hit=qAdmit(run,i);
        return `<div class="${hit?"q-alert":""}"><time>+${num(e.time-first.time)}s</time>
          <div><b>${esc(e.protocol)} · ${esc(e.logon)}</b><small>${esc(e.id)} · ${e.success?"Success":"Failure"}</small></div><span>${run.scores[i].toFixed(4)}<small>${hit?"Alert":"Below cut"}</small></span></div>`;
      }).join("")}</div>
      <div class="q-triage"><span>${d?"Marked for "+d.toLowerCase():"Your decision"}</span>
      <div class="controls">${["Keep","Dismiss"].map(label=>`<button type="button" class="outline" data-mark="${label}" aria-pressed="${d===label}">${label}</button>`).join("")}</div></div>
      ${qEffects(r,run.models[Q.method])}
    </div>`;
}
function qList(state){
  return state.queue.map((r,i)=>{
    const p=r.path,marked=qDecisions.get(qKey(p));
    return `<button class="q-item" type="button" data-review="${i}" aria-pressed="${i===Q.pick}">
      <small>${pad(i+1)}</small><span><b class="mono">${chain([p.hosts[0],p.hosts.at(-1)])}</b>
      <small>${p.steps.length} steps · ${num(p.seconds)} s${marked&&!Q.blind?" · "+marked:""}</small></span>
      <strong class="${qVisible()&&r.match?"q-hit":""}">${qTruth(r,state.local)}</strong></button>`;
  }).join("");
}
function qComparison(state){
  const {run,ranked,limit,edges,references}=state;
  if(!qVisible())return "";
  const comparisons=allowedRules().map(([method,name])=>{
    const r=readQueue(ranked(method),run,limit,edges);
    return `<tr class="${method===Q.method?"q-active":""}"><th><button class="link" data-compare="${method}">${name}</button></th>
      <td>${r.queue.length}</td><td>${r.positions}</td><td>${r.exact}</td><td>${r.quiet}</td>
      <td>${pct(r.exact,r.queue.length)}</td><td>${pct(r.exact,references.length)}</td></tr>`;
  });
  return `<div class="scroll"><table><thead><tr><th>Review rule</th><th>Paths</th><th>Step reads</th><th>Exact</th><th>Exact, no alert</th><th>Yield</th><th>Recall</th></tr></thead><tbody>${comparisons.join("")}</tbody></table></div>
  <p>Yield counts exact matches per reviewed path. Recall counts matches among ${references.length} eligible references. A repeated step costs another read. The 80-read rule stops before a whole path would exceed that limit.</p>`;
}
function renderQueue(){
  if(FP.open)return renderFutures();
  const state=reviewState(),{local,selected,run,exact,references,queue,positions,reviewed}=state;
  const scopes=[["v1","AuthChain v1"],["v2","AuthChain v2"],...(L.local?[["local","Local log"]]:[])];
  return `<div class="heading q-head"><div class="q-chooser"><h1>Path review</h1>
    ${qVisible()?btn("fp-open","Compare 50 simulations",icon("bars",18)+"50 simulations","outline"):""}</div>
    <div class="controls">${select("q-fixture","Review stream",scopes,Q.fixture)}
    ${local?"":select("q-seed","Review seed",[42,43,44].map(s=>[s,"Seed "+s]),Q.seed)}
    ${select("q-method","Ranking method",allowedRules(),Q.method)}
    ${select("q-cost","Review budget",qBudgets,Q.cost)}</div></div>
    ${onFuture()?`<div class="fp-current"><span>Simulation <b>${pad(loadedFuture.draw)} / 50</b> · ${loadedFuture.density==="full"?"Full stream":"Sparse stream"}</span>
      ${btn("fp-original","Restore the original mixed simulation","Original timeline","link")}</div>`:""}
    <div class="q-overview panel"><div><strong>${num(selected.length)}</strong><span>Candidates</span></div>
      <div><strong>${queue.length}</strong><span>In queue</span></div><div><strong>${positions}</strong><span>Step reads</span></div>
      <div><strong>${qVisible()?exact:reviewed}</strong><span>${qVisible()?"Exact matches":"Decisions"}</span></div>
      <div><strong>${qVisible()?pct(exact,references.length):queue.length?pct(reviewed,queue.length):"—"}</strong><span>${qVisible()?"Path recall":"Reviewed"}</span></div>
      <div class="q-options">${select("q-scope","Candidate scope",[["all","All attempts"],["short","2–3 successes"]],Q.scope)}
      ${local?btn("q-local","Score another log","Load log","outline"):btn("q-blind","Toggle reference labels",Q.blind?"Show labels":"Hide labels","outline")}</div></div>
    <div class="q-work">
      <section class="panel q-list"><div class="row"><h2>Review queue</h2><div class="controls">
      ${btn("q-prev","Previous candidate",icon("back"),"outline",Q.pick?"":"disabled")}
      ${btn("q-next","Next candidate",icon("arrow"),"outline",Q.pick+1<queue.length?"":"disabled")}</div></div>
      <div class="q-scroll">${qList(state)||"<p>No candidate paths.</p>"}</div></section>
      <section id="q-inspector" class="panel q-inspector" aria-label="Candidate evidence">${qInspector(state)}</section>
    </div>
    <section class="panel section prose"><h2>${local?"Interpreting local results":"One timeline, four withheld families"}</h2>
    <p>${local?"The local ranking uses no reference labels. Linkage weights come from the AuthChain v2 development simulation. Sign-in risk uses the LANL lab fit and never enters the local linkage score. These candidates require independent investigation.":"Each simulation mixes DCOM, PassTheHash, SSH and WMI with the same background only once. A frozen TGN scores the sign-ins. The browser reconstructs every eligible chain, including subpaths, and ranks them using the selected rule. The fitted ranking models learned from separate, labeled development chains."}</p>
    <p>Sign-ins link through a shared host within 1 to 1,800 seconds. A chain has two to five steps with distinct hosts. The search uses the entire review period, including both ends of each chain. Event risk ${run.inclusive?"≥":"&gt;"} ${run.threshold.toFixed(6)} triggers an alert. Lower-scoring records remain eligible.</p>
    ${qVisible()?`<details id="q-compare"><summary>Compare all ranking rules on these candidates</summary><div id="q-matrix"></div></details>`:""}
    <p>Keep and Dismiss mark a candidate for this session. Press the same button again to clear a decision. Export saves the queue, scores and marks. ${local?"Clearing or replacing the log clears these marks.":"Hiding the labels removes reference information from this screen and its export."}</p></section>`;
}
function qFocus(){
  const el=document.querySelector('[data-review="'+Q.pick+'"]');
  if(!el)return;
  const list=el.parentElement;
  list.scrollTop=Math.max(0,el.offsetTop-(list.clientHeight-el.offsetHeight)/2);
}
function qUpdate(selector){
  render(selector);
  qFocus();
}
function qSelect(id,value){
  const key=id.slice(2);
  if(key==="fixture")Q.future=null;
  Q[key]=key==="seed"?+value:value;
  Q.pick=0;
  qUpdate("#"+id);
}
function queueClick(el){
  if(futureClick(el))return true;
  const {act,review,mark,compare}=el.dataset;
  if(mark||review!==undefined||act==="q-next"||act==="q-prev"){
    if(mark){
      const k=qKey(reviewState().current.path);
      if(qDecisions.get(k)===mark)qDecisions.delete(k);else qDecisions.set(k,mark);
    }else Q.pick=review!==undefined?+review:Q.pick+(act==="q-next"?1:-1);
    qUpdate(mark?'[data-mark="'+mark+'"]':review!==undefined?'[data-review="'+Q.pick+'"]':'[data-act="'+act+'"]');
    if(innerWidth<831&&!mark&&review!==undefined)$("q-inspector").scrollIntoView({block:"start"});
    return true;
  }
  if(compare){
    Object.assign(Q,{method:compare,pick:0});
    qUpdate("#q-method");window.scrollTo(0,0);return true;
  }
  if(act==="q-blind"){Q.blind=!Q.blind;qUpdate('[data-act="q-blind"]');return true;}
  if(act==="q-local"){navigate("lab");inputLab();return true;}
  return false;
}
function exportLinks(metadata){
  if(FP.open)return futureExport(metadata);
  const {local,run,events,queue,selected}=reviewState();
  const records=queue.map(r=>({
    rank:r.rank,decision:qDecisions.get(qKey(r.path))||null,features:r.features,
    contributions:r.contributions,orderingValue:r.value,tier:r.group,alerts:r.hits,
    steps:r.path.steps.map(i=>{const {pathId,step,...e}=events[i];return {...e,score:run.scores[i]};}),
    ...(qVisible()?{exactReference:r.match?.id||null}:{})
  }));
  download("tracepoint-review-"+Q.fixture+".json",{...metadata,source:local?"Unverified local input":onFuture()?"AuthChain seven-hour continuation":"AuthChain mixed simulation",
    fullSimulationSha256:onFuture()?loadedFuture.sha256:undefined,
    selection:{...Q,seed:local?null:Q.seed},candidates:selected.length,threshold:run.threshold,inclusive:run.inclusive,
    localRiskWeights:local?L.local.decision?.sha:undefined,rankingModel:run.models[Q.method]||null,records});
}
