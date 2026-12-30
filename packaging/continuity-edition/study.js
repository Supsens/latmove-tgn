"use strict";
const data = JSON.parse(document.getElementById("evidence").textContent);
const byId = id => document.getElementById(id);
const names = {history:"History",graph:"History + graph",agreement:"Agreement",continuity:"Continuity",rarity:"Rarity"};
const fmt = n => Number(n).toLocaleString("en-US");
const pct = (a,b) => Number(b) ? (100*a/b).toFixed(1)+"%" : "—";
const escape = x => String(x ?? "—").replace(/[&<>"']/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const uniq = (rows,key) => [...new Set(rows.map(r=>String(r[key])))];
const sum = (rows,key) => rows.reduce((n,r)=>n+Number(r[key]),0);
const modelDetails = {
  history:"Uses the time gap, event rarity and historical event scores.",
  graph:"Adds temporal graph scores for both sign-ins to the history model.",
  agreement:"Adds agreement between account, authentication type and logon type.",
  continuity:"Adds recent account arrivals and departures at the starting and relay hosts to the agreement model.",
  rarity:"Ranks by the less rare of the two sign-ins."
};
const selected = id => byId(id).value;
const archive = data.lanl_cases.cases;
const synthetic = data.synthetic_budgets;
const historical = data.previous_misses;
function options(id, values, label=v=>v, preferred) {
  const el=byId(id), prior=el.value;
  el.replaceChildren(...values.map(v=>new Option(label(v),v)));
  if(values.includes(prior)) el.value=prior;
  else if(values.includes(preferred)) el.value=preferred;
}
function facts(items) {
  return '<div class="facts">'+items.map(([title,value])=>'<div><small>'+escape(title)+'</small><strong>'+escape(value)+'</strong></div>').join("")+'</div>';
}
function table(headers,rows,caption) {
  return '<div class="scroll" tabindex="0" role="region" aria-label="'+escape(caption)+'"><table aria-label="'+escape(caption)+'"><thead><tr>'+headers.map(h=>'<th scope="col">'+escape(h)+'</th>').join("")+'</tr></thead><tbody>'+rows.map(({cells,active})=>'<tr'+(active?' class="selected"':'')+'><th scope="row">'+escape(cells[0])+'</th>'+cells.slice(1).map(v=>'<td>'+escape(v)+'</td>').join("")+'</tr>').join("")+'</tbody></table></div>';
}
function eventCard(label,event) {
  const details=[["Event ID",event.event_id],["LANL seconds",event.timestamp],["Account",event.source_user],["Authentication",event.authentication_type],["Logon type",event.logon_type],["Outcome",event.success===true?"Success":event.success===false?"Failure":event.success],["Publisher label",event.annotation]];
  return '<article class="event"><div class="eyebrow">'+escape(label)+'</div><h3>'+escape(event.source_host)+' → '+escape(event.destination_host)+'</h3><dl>'+details.map(([k,v])=>'<dt>'+escape(k)+'</dt><dd>'+escape(v)+'</dd>').join("")+'</dl></article>';
}
function drawArchive() {
  const arm=selected("arm"),shiftRows=archive.filter(r=>r.arm===arm);
  options("shift",uniq(shiftRows,"shift_start").sort((a,b)=>a-b),fmt);
  const leads=shiftRows.filter(r=>String(r.shift_start)===selected("shift"));
  options("rank",uniq(leads,"rank").sort((a,b)=>a-b),v=>"#"+v);
  const row=leads.find(r=>String(r.rank)===selected("rank"));
  const shift=data.lanl_shifts.find(r=>r.arm===arm && r.shift_start===selected("shift") && r.budget==="5");
  const sameShift=archive.filter(r=>String(r.shift_start)===selected("shift"));
  const ranks=uniq(sameShift,"arm").map(a=>{
    const match=sameShift.find(r=>r.arm===a && r.candidate_id===row.candidate_id);
    return {active:a===arm,cells:[names[a]||a,match?"#"+match.rank:"Outside displayed five"]};
  });
  byId("lead").innerHTML='<div class="eyebrow">Ranked pair · '+escape(names[arm]||arm)+'</div><h2>'+escape(row.first.source_host)+' → '+escape(row.first.destination_host)+' → '+escape(row.terminal.destination_host)+'</h2>'+
    facts([["Queue rank","#"+row.rank],["Model score",Number(row.score).toPrecision(5)],["Between sign-ins",fmt(row.terminal.timestamp-row.first.timestamp)+" s"]])+
    '<p>'+escape(modelDetails[arm])+' Candidate <code>'+escape(row.candidate_id)+'</code>. Scores order candidates within a model and shift. Use rank to compare models.</p><div class="pair">'+eventCard("First sign-in",row.first)+eventCard("Terminal sign-in",row.terminal)+'</div><details><summary>Compare this pair across models</summary>'+table(["Model","Rank in this shift"],ranks,"Ranks of the selected candidate")+'</details><p>This shift contains '+fmt(shift.events)+' archived sign-ins, '+fmt(shift.candidates)+' candidate pairs and '+fmt(shift.tagged_terminals)+' tagged terminal events. The explorer includes the first five pairs per model and shift.</p>';
  const rows=data.lanl_summary.filter(r=>r.budget===selected("ab")),scope=rows[0];
  byId("coverage").textContent="In this sampled archive, "+fmt(scope.available_tagged_terminals)+" of "+fmt(scope.tagged_terminals)+" tagged events appeared as candidate terminals. Terminal average precision and recall among available tags are undefined because there are no tagged candidate terminals.";
  const sensitivity=data.lanl_first_endpoint_sensitivity.find(r=>r.arm===arm && r.budget===selected("ab"));
  const modes={continuity_four_history_one:"4 continuity pairs + 1 history sign-in",history_events_five:"5 history sign-ins"};
  byId("fallback").innerHTML=table(["Queue","Pair reviews","Single reviews","Tagged pair terminals","Tagged single sign-ins","All tagged events"],data.lanl_fallback.map(r=>({cells:[modes[r.mode]||r.mode,fmt(r.two_hop_reviews),fmt(r.single_reviews),fmt(r.tagged_two_hop_terminal_hits),fmt(r.tagged_standalone_hits),fmt(r.tagged_events)]})),"Post hoc mixed and standalone queues");
  byId("archiveResults").innerHTML=facts([["Recorded events",fmt(scope.events)],["Shifts",fmt(scope.shifts)],["Tagged terminals",fmt(scope.tagged_terminals)],["Tagged terminals in candidates",fmt(scope.available_tagged_terminals)]])+table(["Model","Reviewed pairs","Tagged hits","Tagged / all","Tagged / available"],rows.map(r=>({active:r.arm===arm,cells:[names[r.arm]||r.arm,fmt(r.reviews),fmt(r.distinct_tagged_hits),pct(r.distinct_tagged_hits,r.tagged_terminals),pct(r.distinct_tagged_hits,r.available_tagged_terminals)]})),"Archived model comparison")+'<p>Available tagged terminals appear in at least one candidate pair. The two percentages use all tagged terminals and available tagged terminals respectively. A dash means the denominator is zero.</p><details><summary>Check the first sign-in instead (post hoc)</summary><p>For '+escape(names[arm])+' at this budget, '+fmt(sensitivity.before_dedup_first)+' of '+fmt(sensitivity.tagged_events)+' tagged events occurred as the first sign-in of a generated pair. '+fmt(sensitivity.after_dedup_first)+' survived route selection and '+fmt(sensitivity.reviewed_first)+' entered the queue.</p></details>';
}
function drawSynthetic() {
  const filtered=synthetic.filter(r=>r.budget===selected("sb")&&(selected("seed")==="all"||r.seed===selected("seed"))),arms=uniq(filtered,"arm");
  const ref=filtered.filter(r=>r.arm===arms[0]);
  const paired=data.synthetic_paired.filter(r=>r.budget===selected("sb") && (selected("seed")==="all"||r.seed===selected("seed")));
  byId("syntheticResults").innerHTML=facts([["Simulator draws",uniq(ref,"seed").length],["Reference prefixes",fmt(sum(ref,"references"))],["Budget recall ceiling",pct(ref.reduce((n,r)=>n+Math.min(+r.available,+r.reviewed),0),sum(ref,"references"))],["Candidate pairs",fmt(sum(ref,"candidates"))]])+table(["Model","Exact hits","Reviews","Precision","Recall","Available","Representatives"],arms.map(arm=>{
    const rs=filtered.filter(r=>r.arm===arm),hits=sum(rs,"hits");
    return {active:arm==="continuity",cells:[names[arm]||arm,fmt(hits),fmt(sum(rs,"reviewed")),pct(hits,sum(rs,"reviewed")),pct(hits,sum(rs,"references")),fmt(sum(rs,"available")),fmt(sum(rs,"representatives"))]};
  }),"Synthetic exact prefix comparison")+'<p>Available counts exact reference pairs in the candidate set. Representatives counts the pairs that survive selection of one representative per route. The budget ceiling is the maximum possible recall given available pairs and review slots in each draw.</p><p>Against History + graph, Continuity recovered more exact pairs on '+paired.filter(r=>Number(r.delta)>0).length+' draws, tied on '+paired.filter(r=>Number(r.delta)===0).length+' and recovered fewer on '+paired.filter(r=>Number(r.delta)<0).length+'.</p>';
}
function drawHistory() {
  const select=r=>r.arm===selected("oldArm")&&(selected("oldSeed")==="all"||r.seed===selected("oldSeed"));
  const rows=historical.filter(select), comp=data.previous_queue_composition.filter(select);
  const refs=sum(rows,"references"), available=sum(rows,"available"), reps=sum(rows,"representatives");
  byId("historicalResults").innerHTML=facts([["Reference pairs",fmt(refs)],["Candidate pairs matching references",fmt(available)],["Exact pairs in queue",fmt(sum(rows,"hits"))]])+
    '<h3>Last stage reached</h3>'+table(["Stage or rank","Reference pairs"],[
      ["Absent from candidates",refs-available],["Lost at route selection",available-reps],["Rank 1–5",sum(rows,"hits")],["Rank 6–10",sum(rows,"rank_6_10")],["Rank 11–25",sum(rows,"rank_11_25")],["Rank 26–50",sum(rows,"rank_26_50")],["Below rank 50",sum(rows,"rank_over_50")]
    ].map(cells=>({cells})),"Historical reference outcomes")+
    '<h3 style="margin-top:18px">What occupied the five slots?</h3>'+table(["Queued pair type","Reviews"],[["Exact incident start","exact"],["Unfinished incident prefix","unfinished_prefix"],["Other pair within one incident","other_within_incident"],["Pair in one background chain","same_background_chain"],["Join across simulator scenarios","different_scenarios"]].map(([label,key])=>({cells:[label,sum(comp,key)]})),"Earlier queue composition");
}
options("arm",uniq(archive,"arm"),v=>names[v]||v,"continuity");
options("ab",uniq(data.lanl_summary,"budget").sort((a,b)=>a-b),v=>v,"5");
options("sb",uniq(synthetic,"budget").sort((a,b)=>a-b),v=>v,"5");
options("seed",["all",...uniq(synthetic,"seed")],v=>v==="all"?"All draws":v);
options("oldSeed",["all",...uniq(historical,"seed")],v=>v==="all"?"All draws":v);
options("oldArm",uniq(historical,"arm"),v=>names[v]||v,"graph");
for(const id of ["arm","shift","rank","ab"]) byId(id).addEventListener("change",drawArchive);
for(const id of ["seed","sb"]) byId(id).addEventListener("change",drawSynthetic);
for(const id of ["oldSeed","oldArm"]) byId(id).addEventListener("change",drawHistory);
let active="arch";
for(const button of document.querySelectorAll("[data-view]")) button.addEventListener("click",()=>{
  active=button.dataset.view; byId("download").hidden=active==="run";
  for(const b of document.querySelectorAll("[data-view]")) {
    const show=b.dataset.view===active;
    b.setAttribute("aria-pressed",String(show)); byId(b.dataset.view).hidden=!show;
  }
});
byId("download").addEventListener("click",()=>{
  const section=active==="arch"?{cases:data.lanl_cases,summary:data.lanl_summary,shifts:data.lanl_shifts,first_endpoint_sensitivity:data.lanl_first_endpoint_sensitivity,fallback:data.lanl_fallback}:active==="synt"?{budgets:synthetic,paired:data.synthetic_paired}:{misses:historical,queue:data.previous_queue_composition};
  const url=URL.createObjectURL(new Blob([JSON.stringify(section,null,2)],{type:"application/json"}));
  const link=document.createElement("a"); link.href=url;link.download="tracepoint-"+active+"-evidence.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
});
byId("return").hidden=!["http:","https:"].includes(location.protocol);
drawArchive();drawSynthetic();drawHistory();
const replayArms=["history","graph","agreement","continuity"];
let replay=null, loadVersion=0;
function validateReplay(result) {
  const integer=n=>Number.isSafeInteger(n)&&n>=0;
  const text=x=>typeof x==="string"&&x.length<=512;
  if(!result || result.format!=="tracepoint-continuity-replay-v1" || !text(result.site) ||
      !integer(result.budget)||!integer(result.event_count)||!Array.isArray(result.shifts)||
      result.shifts.length>64) throw Error("Choose the JSON output from SCORE-LOG.cmd.");
  for(const shift of result.shifts) {
    if(!shift || !integer(shift.start)||!integer(shift.events)||!integer(shift.candidates)) throw Error("Invalid shift summary.");
    for(const arm of replayArms) {
      const cases=shift.arms?.[arm]?.cases;
      if(!Array.isArray(cases)||cases.length>50) throw Error("Invalid model queue.");
      for(const row of cases) if(!row || !integer(row.rank)||!Number.isFinite(row.score)||
          !Array.isArray(row.hosts)||row.hosts.length!==3||!row.hosts.every(text)||
          !text(row.first_event_id)||!text(row.terminal_event_id)||
          !integer(row.first_timestamp)||!integer(row.terminal_timestamp)||!row.observed_features||
          typeof row.observed_features!=="object") throw Error("Invalid scored pair.");
    }
  }
}
function showReplay() {
  const shift=replay.shifts[Number(selected("replayShift"))], arm=selected("replayArm");
  const cases=shift.arms[arm].cases;
  byId("replayResult").innerHTML=facts([["Events in shift",fmt(shift.events)],["Candidate pairs",fmt(shift.candidates)],["Reviewed pairs",fmt(cases.length)]])+
    (cases.length?cases.map(row=>{
      const features=Object.entries(row.observed_features).filter(([,v])=>v===true).map(([k])=>k.replaceAll("_"," "));
      return '<details class="event"><summary>#'+row.rank+' · '+row.hosts.map(escape).join(" → ")+'</summary><p>Score '+escape(row.score.toPrecision(5))+' · '+escape(names[arm])+'</p>'+
        table(["Observation","Event ID","Timestamp (s)"],[{cells:["First",row.first_event_id,row.first_timestamp]},{cells:["Terminal",row.terminal_event_id,row.terminal_timestamp]}],"Local pair observations")+
        '<p>Observed features: '+escape(features.join(", ")||"None recorded")+'.</p></details>';
    }).join(""):'<p>No pair entered this shift’s queue.</p>');
}
byId("scoredFile").addEventListener("change",async()=>{
  const version=++loadVersion, file=byId("scoredFile").files[0];
  replay=null;byId("imported").replaceChildren();byId("importStatus").textContent="";
  if(!file)return;
  try {
    if(file.size>32*1024*1024) throw Error("The viewer reads output files up to 32 MiB.");
    const value=JSON.parse(await file.text());
    if(version!==loadVersion)return;
    validateReplay(value);replay=value;
    byId("importStatus").textContent=replay.site+" · "+fmt(replay.event_count)+" sign-ins · "+fmt(replay.shifts.length)+" shifts · "+fmt(replay.budget)+" reviews per shift";
    if(!replay.shifts.length)return;
    byId("imported").innerHTML='<div class="filters"><label>Log shift starts at<select id="replayShift"></select></label><label>Log scoring model<select id="replayArm"></select></label></div><div id="replayResult"></div>';
    options("replayShift",replay.shifts.map((s,i)=>String(i)),i=>fmt(replay.shifts[i].start));
    options("replayArm",replayArms,v=>names[v],"continuity");
    byId("replayShift").addEventListener("change",showReplay);
    byId("replayArm").addEventListener("change",showReplay);showReplay();
  }catch(error){if(version===loadVersion)byId("importStatus").textContent="Could not read scorer output. "+(error instanceof SyntaxError?"Invalid JSON.":error.message);}
});
