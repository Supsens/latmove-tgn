// The two replays use distinct test populations. Compare alternatives within a panel.
export const sampleNames={
  first_directed:"First · forward",first_symmetric:"First · either",
  uniform_directed:"Uniform · forward",uniform_symmetric:"Uniform · either"
};
export const inputNames={full:"All rows",volume:"Equal volume",withheld:"Pair withheld"};
export function decideReference(cell,reference){
  const ids=reference.edges.map(e=>e.id);
  const steps=ids.map(id=>{
    const score=cell.scores[id];
    if(!Number.isFinite(score))throw Error("Missing held-out case score");
    return {id,score,alert:score>cell.threshold||(cell.inclusive&&score===cell.threshold)};
  });
  const recovered=cell.paths.filter(p=>p.some(id=>ids.includes(id)));
  const exact=recovered.some(p=>p.length===ids.length&&p.every((id,j)=>id===ids[j]));
  return {threshold:cell.threshold,inclusive:cell.inclusive,steps,recovered,exact};
}
export function compareReference(data,selection,ref,model){
  const {fixture,family,seed}=selection,pair=ref.edges[0].protocol;
  const graph=model==="GraphSAGE",arms=graph?sampleNames:inputNames;
  return Object.entries(arms).map(([arm,label])=>{
    const key=graph?[arm,seed,family]:[model,arm,arm==="full"?"all":pair,seed];
    const cell=data[fixture][key.join("/")];
    return {arm,label,...decideReference(cell,ref)};
  });
}
let comparisonModel="TGN";
function compareData(ref){
  const graph=comparisonModel==="GraphSAGE",fold=ref.edges[0].protocol;
  const outcomes=compareReference(graph?STATIC:WITHHELD,I,ref,comparisonModel);
  const support=SUPPORT.filter(r=>r.fixture===I.fixture&&r.fold===fold);
  const exposure=EXPOSURE.find(r=>r.fixture===I.fixture&&r.family===I.family);
  const results=outcomes.map(r=>graph?
    STATIC_MODELS.find(m=>m.arm===r.arm&&m.fixture===I.fixture):
    TYPES.find(m=>m.fixture===I.fixture&&m.scope==="target"&&m.model===comparisonModel&&m.fold===fold&&m.arm===r.arm));
  return {model:comparisonModel,graph,fold,support,exposure,outcomes,results};
}
function comparePanel(){
  const {reference:ref}=investigation();
  const {graph,fold,support,exposure,outcomes,results}=compareData(ref);
  const hold=support.find(r=>r.arm==="withheld");
  const lead=graph?`The original static graph used the first eligible artificial destination for each training event. That concentrated the negatives on seven destinations. Compare uniform draws and the effect of excluding observed edges in either direction.`:
    `Training excluded the name <b>${esc(I.family)}</b>, but contained ${num(exposure.training_background)} background and ${num(exposure.training_attack)} attack events with the same <b>${fold} / Network</b> combination. What changes if we remove this pair from training and validation?`;
  return `<section id="input-comparison" class="panel section prose input-comparison">
  <div class="row"><h2>${graph?"Which negatives trained the static graph?":"What was new to the model?"}</h2>
    ${select("cmp-model","Independent comparison model",[["TGN","TGN · held-out pair"],["XGBoost","XGBoost · held-out pair"],["GraphSAGE","GraphSAGE · negatives"]],comparisonModel)}</div>
  <p>${lead}</p>
  <div class="cmp-note"><b class="mono">${esc(ref.id)}</b><span>Seed ${I.seed}</span><span><i></i>Alert</span><span>Numbers are event scores.</span></div>
  <div class="scroll"><table class="cmp-paths"><thead><tr><th>Training</th><th>Cutoff</th>
    ${ref.edges.map((e,i)=>`<th title="${esc(e.id)}">Step ${i+1}</th>`).join("")}<th>Path result</th></tr></thead>
    <tbody>${outcomes.map(r=>`<tr><th>${r.label}</th><td title="${r.threshold}">${r.inclusive?"≥":"&gt;"} ${r.threshold.toFixed(4)}</td>
    ${r.steps.map(step=>`<td class="${step.alert?"cmp-alert":""}" title="${esc(step.id)} · ${step.score}"><i></i>${step.score.toFixed(4)}<span class="cmp-sr">${step.alert?" Alert":" Below cutoff"}</span></td>`).join("")}
    <td>${r.exact?"Exact":r.recovered.length?"Partial":r.steps.some(s=>s.alert)?"Alert only":"Missed"}</td></tr>`).join("")}</tbody></table></div>
  <p>${graph?`Forward excludes observed source-to-destination links. Either excludes their reverses too. Scores come from one family slice using the original alert-only search. All four fits keep the same training positives.`:
    `The equal-volume fit drops the same number of Network events each hour, regardless of authentication type. The withheld fit saw ${hold.prior_to_first_pos} earlier benign examples of this pair in test before its first labeled instance. These fresh fits score all four families in one timeline, with their own validation cutoffs. They can differ from the single-family replay above.`}</p>
  <details><summary>Compare aggregate results and read the limitations</summary>
    <div class="scroll"><table><thead><tr><th>Training</th>${graph?"":"<th>Pair in training</th>"}<th>Event F1</th><th>FPR</th><th>Any alert</th><th>Touched</th><th>Exact</th></tr></thead>
    <tbody>${results.map((r,j)=>`<tr><th>${outcomes[j].label}</th>${graph?"":`<td>${support.find(s=>s.arm===r.arm).train_pair}</td>`}<td>${r.f1.toFixed(3)}</td><td>${pct(r.fpr,1)}</td>
    <td>${graph?r.detected:r.any_hit} / ${r.references}</td><td>${graph?r.touched:r.touch}</td><td>${r.exact}</td></tr>`).join("")}</tbody></table></div>
    <p>${graph?"All four family slices are pooled over three fits. Slices repeat the same background. A single exact match can recur under multiple fits. This sensitivity analysis followed inspection of the original negatives.":`Only ${fold} / Network rows enter this table after full-stream scoring. Each path repeats at seeds 42–44. The withheld combination uses two categories both known separately. All hosts also appeared in training. First-contact detection remains untested. The fresh TGN fits differed from archived weights, although an independent repeat of one fresh CPU fit matched exactly.`}</p>
    <p>Each fit sets its own threshold for at most 5% of validation events. The step decisions use unrounded scores. A partial match shares an event ID with a predicted path. No result measures performance on a new enterprise.</p>
  </details></section>`;
}
