// A new seven-hour suffix follows the same frozen history for each configuration.
// Display only the controls registered for these suffixes. Rebuild a queue on demand.
export const futureMethods=["linkage_tgn","linkage","closed_types_gap","gap","peak"];
export function readFuture(set,number,density){
  const draw=set.draws[number-1],events={},references=[],runs={},ids=[];
  if(!draw||!["full","sparse"].includes(density))throw Error("Unknown simulation");
  const omitted=new Set();
  for(const [id,steps] of Object.entries(draw.truth)){
    if(density==="sparse"&&!draw.keep.includes(id)){
      for(const i of steps)omitted.add(i);
    }else references.push({id,events:steps,short:steps.length<=3&&steps.every(i=>draw.rows[i-set.offset][5])});
  }
  draw.rows.forEach(([time,from,to,protocol,logon,success],k)=>{
    const i=k+set.offset;
    if(omitted.has(i))return;
    ids.push(i);
    events[i]={time,from,to,protocol,logon,success:Boolean(success),id:"s"+String(number).padStart(2,"0")+"-"+i};
  });
  for(const [seed,base] of Object.entries(set.params)){
    const bytes=Uint8Array.from(atob(draw.scores[density][seed]),c=>c.charCodeAt(0));
    if(bytes.length!==4*ids.length)throw Error("Simulation scores are incomplete");
    const floats=new DataView(bytes.buffer);
    const scores=Object.fromEntries(ids.map((i,k)=>[i,floats.getFloat32(k*4,true)]));
    runs[seed]={...base,references,scores};
  }
  return {runs,events,sha256:draw.sha256};
}
const FP={open:false,fixture:"v2",density:"full",budget:20,draw:1,control:"linkage"};
let loadedFuture=null,futureTicket=0;
const futureId=f=>[f.fixture,f.density,f.draw].join(".");
const plusCount=v=>(v<0?"−":v>0?"+":"")+Math.abs(v).toFixed(2);
const onFuture=()=>Q.future&&loadedFuture?.key===Q.future&&Q.fixture!=="local";
function futureData(){
  const sel=r=>r.fixture===FP.fixture&&r.density===FP.density;
  const records=REPEATS.filter(sel),summary=MEANS.filter(r=>sel(r)&&r.budget===FP.budget);
  const paired=PAIRED.find(r=>sel(r)&&r.budget===FP.budget&&r.left==="linkage_tgn"&&r.right===FP.control);
  const column=m=>m+"_hits"+FP.budget;
  const coverage=COVER.find(sel);
  const points=Array.from({length:50},(_,i)=>{
    const rows=records.filter(r=>r.draw===i+1);
    const sum=m=>rows.reduce((total,r)=>total+r[column(m)],0);
    return {draw:i+1,delta:(sum("linkage_tgn")-sum(FP.control))/3,rows};
  });
  return {summary,paired,points,coverage,column};
}
function futureBars(points,paired){
  const limit=Math.max(1,Math.ceil(Math.max(...points.map(d=>Math.abs(d.delta)))));
  return `<div class="fp-key"><span><i></i>${paired.wins} better</span><span><i></i>${paired.ties} tied</span><span><i></i>${paired.losses} worse</span></div>
  <div class="fp-frame">
    <div class="fp-axis"><span>+${limit}</span><span>0</span><span>−${limit}</span></div>
    <div class="fp-bars" role="group" aria-label="Differences in exact paths by simulation. Use left and right arrows to change simulation.">
    ${points.map(({draw,delta})=>{
      const tip="Simulation "+pad(draw)+", "+plusCount(delta)+" exact paths";
      return `<button data-draw="${draw}" tabindex="${FP.draw===draw?0:-1}" aria-pressed="${FP.draw===draw}"
        title="${tip}" aria-label="${tip}" class="${delta<0?"fp-down":delta===0?"fp-tie":""}">
        <b style="height:${Math.abs(delta)*50/limit}%"></b></button>`;
    }).join("")}
    </div>
  </div>
  <div class="fp-ticks"><span>01</span><span>10</span><span>20</span><span>30</span><span>40</span><span>50</span></div>`;
}
function futureDetail(data){
  const {rows,delta}=data.points[FP.draw-1],r=rows[0];
  return `<div class="row"><h2>Simulation ${pad(FP.draw)}</h2><div class="controls">
    ${btn("fp-prev","Previous simulation",icon("back",18),"outline",FP.draw===1?"disabled":"")}
    ${btn("fp-next","Next simulation",icon("arrow",18),"outline",FP.draw===50?"disabled":"")}</div></div>
    <p>${num(r.events)} events · ${num(r.proposals)} candidates<br>${r.references} complete references</p>
    <div class="fp-pair"><strong>${plusCount(delta)}</strong><span>exact paths on average</span></div>
    <table><thead><tr><th>Seed</th><th>With TGN</th><th>${qMethods[FP.control]}</th></tr></thead>
    <tbody>${rows.map(row=>`<tr><th>${row.seed}</th><td>${row[data.column("linkage_tgn")]}</td><td>${row[data.column(FP.control)]}</td></tr>`).join("")}</tbody></table>
    <div class="controls">${select("fp-seed","Open simulation with model seed",[42,43,44].map(s=>[s,"Seed "+s]),Q.seed)}
    ${btn("fp-load","Open this simulation in path review","Review paths "+icon("arrow",17),"solid")}</div>`;
}
function renderFutures(){
  const data=futureData(),{paired:p,points,summary,coverage}=data;
  return `<div class="heading fp-head"><div class="row"><h1>Simulation study</h1>
    ${btn("fp-back","Back to path review",icon("back",18)+" Path review","outline")}</div>
    <div class="controls">
    ${select("fp-fixture","Simulation configuration",[["v1","AuthChain v1"],["v2","AuthChain v2"]],FP.fixture)}
    ${select("fp-density","Simulation density",[["full","120 paths"],["sparse","4 paths"]],FP.density)}
    ${select("fp-budget","Comparison budget",[[20,"20 reviews"],[80,"80 step reads"]],FP.budget)}
    </div></div>
    <section class="panel fp-work">
    <div class="fp-plot"><div class="row"><h2>Linkage + TGN versus</h2>
      ${select("fp-control","Compare Linkage + TGN against",futureMethods.slice(1).map(m=>[m,qMethods[m]]),FP.control)}</div>
      <div class="fp-lead"><b>${plusCount(p.delta)}</b><div>exact paths per simulation
      <small>Paired 95% interval &nbsp; ${plusCount(p.lower)} to ${plusCount(p.upper)}</small></div></div>
      ${futureBars(points,p)}
      <p>Select a bar to inspect that simulation. Each difference averages three model seeds on the same seven hours of activity.</p>
    </div><aside class="fp-case" id="fp-case" aria-live="polite">${futureDetail(data)}</aside>
    </section>
    <section class="panel section prose fp-results"><h2>Across all 50 simulations</h2>
      <div class="scroll"><table><thead><tr><th>Review rule</th><th>Exact paths</th><th>95% interval</th><th>Recall</th><th>Reviews</th><th>Step reads</th><th>Zero hits / 150</th></tr></thead>
      <tbody>${summary.map(r=>`<tr class="${r.method===FP.control?"fp-compared":""}"><th>${qMethods[r.method]}</th>
      <td>${r.mean.toFixed(2)}</td><td>${r.lower.toFixed(2)} – ${r.upper.toFixed(2)}</td><td>${pct(r.recall,1)}</td><td>${r.reviews.toFixed(1)}</td>
      <td>${r.steps.toFixed(1)}</td><td>${r.zero_fits}</td></tr>`).join("")}</tbody></table></div>
      <p>All ${coverage.references} reference paths appeared among the candidates in every simulation. Requiring every step to trigger an alert would leave no complete path in ${coverage.no_complete} of 150 runs.
      ${FP.budget===20?"Reviewing 20 paths chosen uniformly would recover "+coverage.uniform20.toFixed(2)+" on average.":"Every step counts, including repeats. Review stops before the next proposal would exceed 80 steps."}</p>
      <details><summary>How the simulations were paired</summary>
      <p>Each configuration shares one 41-hour training and validation history. We appended 50 independently generated seven-hour continuations. The 120-path version includes 30 paths for each withheld family. Its four-path counterpart keeps one per family and all background events. We then replay the event model from the same starting state. Both the memory and the competing paths can change.</p>
      <p>We resampled the 50 simulations 20,000 times, retaining all three fits together. The intervals describe this generator and these fixed models. Real incident recovery remains unmeasured. The browser reconstructs candidate paths and ranks from the simulation events and saved sign-in scores when you open a queue.</p></details>
    </section>`;
}
function markFuture(n,moveFocus){
  FP.draw=Math.max(1,Math.min(50,n));
  document.querySelectorAll("[data-draw]").forEach(el=>{
    const chosen=+el.dataset.draw===FP.draw;
    el.tabIndex=chosen?0:-1;el.setAttribute("aria-pressed",chosen);
    if(chosen&&moveFocus)el.focus({preventScroll:true});
  });
  $("fp-case").innerHTML=futureDetail(futureData());
}
function changeFuture(id,value){
  futureTicket++;
  const key=id.slice(3);
  if(key==="seed"){Q.seed=+value;return;}
  FP[key]=key==="budget"?+value:value;
  render("#"+id);
}
async function loadFuture(el){
  const token=++futureTicket,choice={...FP},key=futureId(choice);
  el.disabled=true;
  el.textContent="Linking…";
  try{
    const example=readFuture(FUTURES[choice.fixture],choice.draw,choice.density);
    const inventory=await buildInventory(passiveEvents(example.events),false,LOGS);
    if(token!==futureTicket||!el.isConnected)return;
    const expected=REPEATS.find(r=>r.fixture===choice.fixture&&r.density===choice.density&&r.draw===choice.draw);
    if(inventory.length!==expected.proposals)throw Error("Candidate count differs from the study.");
    loadedFuture={key,...choice,...example};
    qInventory.set("future",inventory);
    qRanking.clear();
    Object.assign(Q,{fixture:choice.fixture,future:key,method:"linkage_tgn",
      scope:"all",cost:choice.budget===80?"edges":"20",pick:0,blind:false});
    FP.open=false;
    qUpdate("#q-method");window.scrollTo(0,0);
  }catch(err){
    el.disabled=false;el.textContent="Review paths";toast("Unable to open this simulation. "+err.message);
  }
}
function futureClick(el){
  const {act,draw}=el.dataset;
  if(act==="fp-open"){
    if(!onFuture())Object.assign(FP,{fixture:Q.fixture,budget:Q.cost==="edges"?80:20});
    FP.open=true;render("#fp-fixture");window.scrollTo(0,0);return true;
  }
  if(act==="fp-back"){futureTicket++;FP.open=false;render("#q-fixture");window.scrollTo(0,0);return true;}
  if(act==="fp-original"){
    Q.future=null;Q.pick=0;render("#q-fixture");window.scrollTo(0,0);return true;
  }
  if(act==="fp-load"){loadFuture(el);return true;}
  if(draw||act==="fp-prev"||act==="fp-next"){
    futureTicket++;
    markFuture(draw?+draw:FP.draw+(act==="fp-prev"?-1:1),!!draw);
    if(!draw){
      document.querySelector('[data-act="'+act+'"]:not(:disabled)')?.focus({preventScroll:true});
      if(document.activeElement===document.body)document.querySelector('[data-draw="'+FP.draw+'"]').focus({preventScroll:true});
    }
    return true;
  }
  return false;
}
function futureExport(metadata){
  const {summary,paired,points,coverage}=futureData();
  download("tracepoint-simulations-"+FP.fixture+"-"+FP.density+".json",{
    ...metadata,selection:FP,source:"AuthChain simulation replications with fixed histories",
    units:FP.budget===20?"20 proposals":"80 step reads",summary,paired,coverage,points
  });
}
