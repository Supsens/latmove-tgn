// The authentication exports contain different forms of source evidence.
const resolver={scope:"all",seed:42};
const endpointTitles={
  all:"All 14 files",previous_10:"Earlier 10 files",added_4:"Added 4 files",
  explicit_distinct:"Distinct addresses",local:"Local logins",unresolved:"Workstation aliases",
  SSH:"SSH events",Windows:"Windows events"
};
function endpointResult(){
  const group=EXPORTED.find(g=>g.scope===resolver.scope);
  const row=group.fits.find(g=>g.fit===L.sort+"-"+resolver.seed);
  const cohorts=["explicit_distinct","local","unresolved"].map(k=>EXPORTED.find(g=>g.scope===k));
  const best=row.best_first==null?"No eligible stage labels":row.best_first===row.best_last?
    "First labeled event at rank "+num(row.best_first):"First label tied across ranks "+num(row.best_first)+"–"+num(row.best_last);
  return `<div class="endpoint-readout"><span><b>${num(group.events)}</b> events</span><span><b>${group.tags}</b> labels</span>
    <span><b>${num(row.alerts)}</b> alerts</span><span><b>${row.hits}</b> hits</span>
    <span><b>${row.ap==null?"—":row.ap.toFixed(6)}</b> AP</span></div>
    <p class="context-note">${best}. ${row.ap==null?"Average precision is undefined for this subset.":"The rank is within this selection."} The model uses ${L.sort==="auth"?"sign-ins only":"the joint fit with flow inputs set to zero"}. Select the input above to change it.</p>
    <div class="endpoint-mix" role="img" aria-label="Source evidence in the complete cohort">
      ${cohorts.map(c=>`<i style="width:${c.events/3448*100}%"></i>`).join("")}</div>
    <div class="endpoint-labels">${cohorts.map(c=>`<span><i></i>${endpointTitles[c.scope]} <b>${num(c.events)}</b> · ${c.tags} labels</span>`).join("")}</div>`;
}
function endpointPanel(){
  const missing=INTAKE.reduce((n,s)=>n+s.missing_success_tags,0);
  const stage=DISPOSITION.reduce((n,s)=>n+s.stage_missing,0);
  const overlaps=INTAKE.reduce((n,s)=>n+s.duplicate_rows,0);
  return `<section class="panel section prose endpoint">
    <div class="row"><h2>Unraveled source evidence</h2><div class="controls">
    ${select("endpoint-scope","Source subset",Object.entries(endpointTitles),resolver.scope)}
    ${select("endpoint-seed","Source replay seed",[42,43,44].map(s=>[s,"Seed "+s]),resolver.seed)}
    </div></div>
    <div id="endpoint-panel" aria-live="polite">${endpointResult()}</div>
    <p>Across all 14 files, 23 labels corresponded to failed attempts with an unresolved workstation name. Four more appeared on local events. None of the labeled records supplied two distinct addresses.</p>
    <details><summary>How 12 independent host timelines were formed</summary>
      <p>We combined eight SSH files and six Windows exports. Two hosts contributed two Windows files each. Matching records across those files removed ${num(overlaps)} duplicate observations. The four additional files supplied 1,456 eligible events and no new stage labels.</p>
      <p>Another ${missing} distinct Windows logins labeled as lateral movement succeeded but lacked a usable source. Those records cannot form an edge. Separately, ${num(stage)} Windows failure records lacked a usable stage. Neither group entered the score table. A missing source differs from a recorded workstation alias without a known IP mapping.</p>
      <div class="scroll"><table><thead><tr><th>Host clock</th><th>Files</th><th>Eligible</th><th>Labels</th><th>Source address</th><th>Overlap</th><th>Labels missing source</th></tr></thead>
      <tbody>${INTAKE.map(c=>`<tr><th>${esc(c.cohort)}</th><td>${c.files}</td><td>${num(c.events)}</td><td>${c.tags}</td><td>${num(c.from_address)}</td><td>${num(c.duplicate_rows)}</td><td>${c.missing_tags}</td></tr>`).join("")}</tbody></table></div>
    </details></section>`;
}
