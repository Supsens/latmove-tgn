const L={index:0,source:"all",local:null,mask:"",sort:"joint"};
function currentRun(){
  const local=L.source==="local";
  const {cases,events}=local?L.local:JOINT;
  const list=cases.filter(c=>({all:true,local:true,flow:events[c.id].count>0,alerts:c.score>=JOINT.threshold,tags:c.tagged,missed:c.tagged&&c.score<JOINT.threshold})[L.source]);
  const c=list[L.index], e=events[c.id];
  const values={};
  for(const mask of ["","noSource","noDestination","noFlow"])values[mask]=graphScore(JOINT,e,c.history,events,mask);
  return {local,list,c,e,events,values};
}
const maskNames={"":"All evidence",noSource:"Hide source history",noDestination:"Hide destination history",noFlow:"Hide flow features"};
function switches(){
  return [["all","All examples"],["alerts","Model alerts"],["tags","Tagged events"],["missed","Missed tags"],["flow","With flow data"],...(L.local?[["local","Local input"]]:[])];
}
function labContent(){
  const {c,e,events,values,local,list}=currentRun(), score=values[L.mask],flag=score>=JOINT.threshold;
  const rows=c.history.flatMap((side,i)=>side.map(item=>({side:i,record:events[item.id]}))).sort((a,b)=>a.record.time-b.record.time);
  return `<div class="heading"><h1>LANL inference lab</h1><div class="controls">
    ${select("source","Record set",switches(),L.source)}
    ${btn("graph-input","Score records",icon("upload",18)+"Score records","solid")}</div></div>
  <section class="panel section bench">
    <div class="row"><div class="controls"><span>Event</span>
      ${select("event","Event ID",list.map((a,i)=>[i,a.id]),L.index)}
      <small>${L.index+1} / ${list.length}</small></div>
      <div class="controls">${btn("lab-prev","Previous event",icon("back"),"outline",L.index?"":"disabled")}
      ${btn("lab-next","Next event",icon("arrow"),"outline",L.index+1===list.length?"disabled":"")}</div></div>
    <div class="lab-grid"><div class="observation"><div>
      <p>${local?"Local input":"LANL · Test partition"} / t = ${num(e.time)} s</p>
      <h2 class="chain mono">${chain([e.source,e.destination])}</h2>
      <p>${esc(e.auth)} · ${esc(e.logon)} · ${e.success?"Success":"Failure"}</p></div>
      <div class="flow"><small>Completed flows · Prior 30 min</small><b>${num(e.count)} flows &nbsp; / &nbsp; ${num(e.bytes)} bytes</b>
      <p>${e.count?`TCP ${pct(e.tcp,1)} · UDP ${pct(e.udp,1)}`:"No completed same-pair flows in the window"}</p></div></div>
    <div class="response"><div class="row"><h3>TGNN risk score</h3><b class="${flag?"partial":"yes"}">${flag?"Alert":"Below cutoff"}</b></div>
    <div class="value mono">${score.toFixed(5)}</div><div class="gauge"><i style="width:${score*100}%"></i><u style="left:${JOINT.threshold*100}%"></u></div>
    <p>Validation cutoff ${JOINT.threshold.toFixed(5)} · ${local?"No labels":c.tagged?"Red-team tag":"Unmatched event"}</p>
    ${select("mask","History intervention",Object.entries(maskNames),L.mask)}
    <p>${L.mask?`Score change ${score>=values[""]?"+":""}${(score-values[""]).toFixed(5)} with this evidence removed. Weights and cutoff are unchanged.`:"The browser evaluates the trained weights. Hide one input group to measure its effect on this score."}</p></div></div>
    <div class="row"><h3>Earlier host activity</h3><small>Up to four records per endpoint</small></div>
    <div class="scroll"><table><thead><tr><th>Earlier by</th><th>History</th><th>Connection</th><th>Auth</th><th>Flow bytes</th><th>Outcome</th></tr></thead>
      <tbody>${rows.map(({side,record:r})=>`<tr class="${L.mask===(side?"noDestination":"noSource")?"excluded":""}"><td>${seconds(e.time-r.time)}</td>
      <td>${side?"Destination":"Source"}</td><td><span class="chain mono">${chain([r.source,r.destination])}</span></td><td>${esc(r.auth)}</td>
      <td>${L.mask==="noFlow"?"Masked":num(r.bytes)}</td><td>${r.success?"Success":"Failure"}</td></tr>`).join("")||'<tr><td colspan="6">Neither endpoint has earlier records in this input.</td></tr>'}</tbody></table></div>
    <p class="context-note">${local?"This log starts without history. Scores are unverified and stored only in the current session.":"This is a selected replay of 266 events including all 230 alerts, all 50 tags and the 20 highest-scored flow-present rows, with overlaps. The model sees the earlier sign-ins at each endpoint. The test partition was sampled."} Scores indicate priority for review. Removing inputs is a sensitivity test.</p>
    ${!local&&c.tagged?btn("age-detail","Test recency on this event","Test recency on this event "+icon("down",17),"link"):""}
    ${L.local?btn("drop-local","Clear imported records","Clear imported records","link"):""}
  </section>
  ${local?localLeads():""}
  <section class="panel section"><h2>Does adding flow history help?</h2>
    <p class="context-note">Both PyTorch models use the same initialization and training order within each seed. One model receives zeros for all flow inputs. The other also sees completed-flow counts, bytes and TCP and UDP shares.</p>
    <div class="scroll"><table><thead><tr><th>Seed</th><th>Inputs</th><th>AP</th><th>F1</th><th>FPR*</th><th>Alerts</th><th>Tags found</th></tr></thead>
    <tbody>${JOINT.runs.map(r=>`<tr><td>${r.seed}</td><th>${r.model==="joint"?"Sign-ins + flow":"Sign-ins"}</th><td>${(+r.average_precision).toFixed(4)}</td><td>${(+r.f1).toFixed(4)}</td><td>${(+r.fpr*100).toFixed(4)}%</td><td>${r.alerts}</td><td>${r.matches} / 50</td></tr>`).join("")}</tbody></table></div>
    <p class="context-note">*FPR treats untagged rows as negatives. Some may be unlabeled incidents. Only 1,477 of 250,050 test events had a prior completed flow on the same directed pair within 30 minutes. None of the 50 tags did.</p>
    <details><summary>Compare seven archived detectors</summary>
    <div class="row"><p>Inspect a saved sign-in and its preceding traffic.</p>${btn("archive","Inspect archived cases","Inspect archived cases "+icon("ne",17),"link")}</div>
    <p>These earlier fits use different objectives and training information. Delay here measures time from the first test tag to the first matched alert anywhere on the stream. A dash means none matched.</p>
    <div class="scroll"><table><thead><tr><th>Model</th><th>Flow inputs</th><th>AP</th><th>F1</th><th>FPR*</th><th>Delay</th><th>Alerts</th></tr></thead>
    <tbody>${AUDIT.models.map(r=>`<tr><th>${esc(r.name)}</th><td>${r.flow?"Yes":"No"}</td><td>${r.ap.toFixed(4)}</td><td>${r.f1.toFixed(4)}</td><td>${(100*r.fpr).toFixed(4)}%</td><td>${seconds(r.delay)}</td><td>${r.alerts}</td></tr>`).join("")}</tbody></table></div></details>
  </section>${!local?hRender():""}${flowExposure()}`;
}
function archiveCase(id="197244237"){
  const e=AUDIT.cases.find(c=>c.id===id);
  modal("Archived detector comparison",`<div class="row"><b class="chain">${chain([e.source,e.destination])}</b>
    ${select("archive-id","Archived event",AUDIT.cases.map(c=>[c.id,c.id]),id)}</div>
    <p>${esc(e.reason)} This example comes from the earlier detector comparison.</p>
    <p>${esc(e.auth)} · ${esc(e.logon)} · ${e.success?"Success":"Failure"} · t = ${num(e.time)} s</p>
    <table><thead><tr><th>Prior window</th><th>Flows</th><th>Bytes</th><th>TCP</th><th>UDP</th></tr></thead><tbody>
    ${e.flows.map(r=>`<tr><td>${r.seconds/60} min</td><td>${r.count}</td><td>${num(r.bytes)}</td><td>${r.count?pct(r.tcp,1):"—"}</td><td>${r.count?pct(r.udp,1):"—"}</td></tr>`).join("")}</tbody></table>
    <div class="scroll"><table><thead><tr><th>Model</th><th>Risk</th><th>Cutoff</th><th>Alert</th></tr></thead><tbody>
    ${AUDIT.models.map(m=>`<tr><th>${esc(m.name)}</th><td>${e.scores[m.id].score.toFixed(4)}</td><td>${esc(m.operator)} ${m.threshold.toFixed(4)}</td><td>${e.scores[m.id].alert?"Yes":"No"}</td></tr>`).join("")}</tbody></table></div>`);
}
function demoInput(){
  const flow={kind:"flow",end:101,source:"H01",destination:"H02",protocol:"TCP",bytes:7864};
  const auth={kind:"auth",time:110,source:"H01",destination:"H02",auth:"Kerberos",logon:"Network",success:true};
  return [flow,auth,{...auth,time:115,source:"H03",success:false},{...auth,time:120,source:"H02",destination:"H04",auth:"NTLM"}].map(e=>JSON.stringify(e)).join("\n");
}
function inputLab(){
  modal("Score local records",`<p>Use anonymized authentication and completed flow records in JSONL. The sample below is illustrative. Replace it or choose a file. Processing stays in this browser.</p>
    <label for="graph-file">Open a JSONL file</label> <input id="graph-file" type="file" accept=".jsonl,.ndjson,.txt">
    <textarea id="graph-log" spellcheck="false" aria-label="Authentication and flow records">${esc(demoInput())}</textarea>
    <p class="muted">Use whole seconds for time and flow end. Each sign-in sees only flows that finished on the same directed pair during the preceding 1,800 seconds. Use the exact fields above and up to 2,048 records in 2 MiB. Do not include labels or credentials.</p>
    <p class="error" role="status" id="input-error"></p>
    ${btn("run-model","Run local TGNN","Run local TGNN "+icon("arrow",17),"solid")}`);
}
async function runLocal(){
  try {
    const input=$("graph-log").value;
    if(new Blob([input]).size>2097152)throw Error("Choose a file no larger than 2 MiB.");
    const incoming=simulate(JOINT,input);
    incoming.leads=[false,true].map(gate=>localPaths(incoming,JOINT.threshold,gate));
    const submit=document.querySelector('[data-act="run-model"]');
    submit.disabled=true;
    const ranked=await prepareQueueInput(incoming);
    if(!submit.isConnected||!$("modal").open)return;
    clearQueueInput();
    qInventory.set("local",ranked);
    L.local=incoming;L.gate=false;L.lead=0;L.index=0;L.mask="";L.source="local";
    $("modal").close();render();
    toast("Scored "+L.local.cases.length+" authentication records.");
  }catch(err){
    const submit=document.querySelector('[data-act="run-model"]');
    if(submit)submit.disabled=false;
    if($("input-error"))$("input-error").textContent=err.message;
  }
}
function publicTable(){
  return `<section class="panel section" id="datasets"><div class="row"><h2>Public datasets</h2>${select("public-model","Transfer model",[["joint","Sign-ins + flow"],["auth","Sign-ins only"]],L.sort)}</div>
    <p class="context-note">These models keep the weights and cutoffs learned on the enriched LANL sample. The other datasets have different labels and supply no matching flow feed. Those channels receive zeros. AP measures ranking within a dataset. Rates average three fits against the available tags.</p>
    <div class="scroll"><table><thead><tr><th>Test source</th><th>Events</th><th>Labels</th><th>AP</th><th>F1</th><th>Recall</th><th>FPR</th></tr></thead>
    <tbody>${PUBLIC.sites.map(s=>{
      const r=s.models.find(m=>m.id===L.sort);
      return `<tr><th>${esc(s.name)}</th><td>${num(s.events)}</td><td>${num(s.positives)}</td><td>${r.ap.toFixed(4)}</td><td>${r.f1.toFixed(4)}</td><td>${r.recall>0&&r.recall<.001?(100*r.recall).toFixed(4)+"%":pct(r.recall,1)}</td><td>${(r.fpr*100).toFixed(3)}%</td></tr>`;
    }).join("")}</tbody></table></div>
    <p class="context-note">On the public simulation, all four matched alerts from the joint model at seed 43 were self-loops. None of the six models flagged a tagged transition between distinct endpoints. Unraveled uses stage annotations and RBA uses account-takeover labels.</p><details><summary>Labels, provenance and seed variation</summary>
      ${PUBLIC.sites.map(s=>{
        const model=s.models.find(m=>m.id===L.sort);
        return `<h3><a class="link" href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)} ${icon("ne",17)}</a></h3>
        <p>${esc(s.scope)} · ${esc(s.target)}</p>
        <div class="scroll"><table><thead><tr><th>Seed</th><th>AP</th><th>Alerts</th><th>TP</th><th>Unmatched</th><th>Misses</th><th>Unflagged, no tag</th></tr></thead>
        <tbody>${model.runs.map(r=>`<tr><td>${r.seed}</td><td>${r.ap.toFixed(4)}</td><td>${r.alerts}</td><td>${r.tp}</td><td>${r.fp}</td><td>${r.fn}</td><td>${r.tn}</td></tr>`).join("")}</tbody></table></div>`;
      }).join("")}
    </details></section>`;
}
