// A separate post hoc diagnostic of the authentication-only fits. The joint
// model and the 250,050 targets in the sampled benchmark are never modified.
const H={seed:42,id:"189071409",scope:"source"};
const hScopes={source:"Source ages",destination:"Destination ages",both:"Both endpoints"};
const hCorners=[["Original history",false,false],["Swap ages only",false,true],["Swap all other inputs",true,false],["Omit test tag writes",true,true]];
function historyProbe(){
  const model=AGES.models[H.seed],targets=AGES.targets;
  const runs=targets.map(t=>hCorners.map(([,other,age])=>crossAge(model,t,H.scope,other,age)));
  const i=targets.findIndex(t=>t.id===H.id);
  return {target:targets[i],threshold:model.threshold,sha:model.sha,scores:runs[i],
    counts:hCorners.map((_,j)=>runs.filter(r=>r[j]>=model.threshold).length)};
}
function hRender(){
  const {target,threshold,scores,counts}=historyProbe();
  const group=H.scope==="both"?[0,1]:H.scope==="source"?[0]:[1];
  const arms={full:"Original",tagged:"Omit all tags",pretest:"Omit earlier tags",test_only:"Omit test tags",uniform:"Random deletions",matched:"Matched deletions"};
  const source=AGES.targets;
  const table=WRITE.filter(r=>+r.seed===H.seed);
  return `<section class="panel section age-test" id="history-probe">
    <div class="row"><h2>How much does recency matter?</h2>
    <div class="controls">${select("age-seed","Authentication fit",[42,43,44].map(n=>[n,"Seed "+n]),H.seed)}
    ${select("age-case","Tagged event",source.map((t,i)=>[t.id,pad(i+1)+" · "+t.id]),H.id)}
    ${select("age-scope","Which message ages to swap",Object.entries(hScopes),H.scope)}</div></div>
    <p class="context-note">This separate test uses the sign-in model without flows. Keep all 250,050 scoring targets. Stop tagged test logins from entering later histories, then swap message ages between the two histories one slot at a time, oldest to newest.</p>
    <div class="age-results">
      <div><div class="age-key"><span>History used</span><span>Risk</span><span>Hits / 50</span></div>
      ${hCorners.map(([label],i)=>`<div class="age-row"><span>${label}</span><span>${scores[i].toFixed(5)}</span><b>${counts[i]}</b>
        <i title="Validation cutoff ${threshold.toFixed(6)}"><b style="width:${scores[i]*100}%" class="${scores[i]>=threshold?"a-flag":""}"></b><u style="left:${threshold*100}%"></u></i></div>`).join("")}
        <p>Risk at or above ${threshold.toFixed(5)} raises an alert. Each bar is a fresh calculation for the selected tag. Counts cover all 50 tags.</p>
      </div>
      <div class="age-right"><div class="age-caption"><span>Message ages</span><b>Original</b><strong>Omitted</strong></div>
      ${group.map(s=>`<div class="age-group">${target.full[s].map((slot,i)=>{
        const a=slot[2],b=target.omit[s][i][2];
        const pos=t=>(100*Math.log1p(t)/Math.log1p(30*86400)).toFixed(4);
        return `<div class="age-slot"><span>${s?"Dst":"Src"} ${i+1}</span><div>
        <i style="left:${Math.min(pos(a),pos(b))}%;width:${Math.abs(pos(a)-pos(b))}%"></i>
        <b style="left:${pos(a)}%"></b><strong style="left:${pos(b)}%"></strong></div>
        <span>${num(a)}</span><span>${num(b)}</span></div>`;
      }).join("")}</div>`).join("")}
      <p>Time since each earlier message in seconds, shown on a log scale from zero to 30 days. Coincident markers mean the ages are unchanged.</p></div>
    </div>
    <details><summary>See the fixed-queue experiment and deletion controls</summary>
      <div class="scroll"><table><thead><tr><th>History update rule</th><th>Draws</th><th>Mean AP</th><th>Mean hits</th><th>Unmatched alerts</th></tr></thead>
      <tbody>${table.map(r=>`<tr><th>${arms[r.arm]}</th><td>${r.runs}</td><td>${r.ap.toFixed(5)}</td><td>${r.hits.toFixed(2)}</td><td>${r.unmatched.toFixed(2)}</td></tr>`).join("")}</tbody></table></div>
      <p>The sampled benchmark retained every tag. Omission removes those writes from all periods, the two earlier periods or the test period alone. The controls delete as many untagged writes as there are tags per split, uniformly or matched by sign-in class and eight-hour interval. No same-class untagged test event shares a tagged source. These controls rarely change the history of a tagged event.</p>
      <p>Both endpoints have four occupied slots for every tag under both test histories. The hybrid scores change the selected ages or all remaining inputs. Combining inputs this way may create histories that never occurred. This retrospective check measures model sensitivity. It cannot assign a cause to a network incident.</p>
    </details>
  </section>`;
}
function changeAge(id,v){
  if(id==="age-seed")H.seed=Number(v);
  if(id==="age-case")H.id=v;
  if(id==="age-scope")H.scope=v;
  $("history-probe").outerHTML=hRender();
  $(id).focus({preventScroll:true});
}
