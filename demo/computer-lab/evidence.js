"use strict";
const el = id => document.getElementById(id);
const n = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const f4 = x => x.toFixed(4);
const fmt = new Intl.NumberFormat();
const signed = x => (x < 0 ? "−" : "+") + f4(Math.abs(x));
function table(headers, rows, highlightLast = false) {
  const div = n("div", undefined, "table-scroll");
  const t = n("table");
  const head = t.createTHead().insertRow();
  headers.forEach(h => { const th=n("th", h); th.scope="col"; head.append(th); });
  const body = t.createTBody();
  rows.forEach((row,i) => {
    const tr=body.insertRow();
    if (highlightLast && i === rows.length-1) tr.className="mean";
    row.forEach(val => {tr.insertCell().textContent=val;});
  });
  div.append(t); return div;
}
function sources(study,data) {
  const target=el("sources-"+study);
  for (const c of data.caveats) target.append(n("p",c,"note"));
  const list=n("ul",undefined,"src-list");
  data.sources.forEach(s=>list.append(n("li",s)));
  target.append(list);
  const anchor=el("csv-"+study);
  anchor.href="/exports/"+study+".csv"; anchor.hidden=false;
}
function rank(rows,key) {
  return [...rows].sort((a,b)=>b[key]-a[key] || a.label.localeCompare(b.label));
}
const cols = ["Model", "Average precision", "F1", "Precision", "Recall"];
const cellRow = r => [r.label, ...["average_precision","f1","precision","recall"].map(k=>f4(r[k]))];
function benchmark(data) {
  sources("benchmark",data);
  const byAP=rank(data.rows,"average_precision"), byF1=rank(data.rows,"f1");
  const base=data.rows.find(r=>r.id==="tgn");
  el("interpretation").append(
    n("p", byAP[0].label+" leads on average precision.","finding"),
    n("p", byF1[0].label+" leads on F1.","highlight"),
    n("p","Base TGN beat GraphSAGE on average precision in "+data.ap_wins_over_graphsage
      +" of "+data.paired_seed_count+" paired seeds. Its higher mean is not a consistent win.","note"),
  );
  el("table-benchmark").append(n("p",
    fmt.format(data.sample_sizes.test_events)+" test records, including "+
    fmt.format(data.sample_sizes.test_positives)+" labeled positives. Same split for every seed.","note"),
    table(cols,byAP.map(cellRow)), n("h3","How much did the seed matter?"),
    table(["Seed","Base TGN AP","GraphSAGE AP","GRU AP"],data.paired_ap.map(
      r=>[r.seed,f4(r.tgn_ap),f4(r.graphsage_ap),f4(r.gru_ap)])));
  for (const id of ["metric-ap","metric-f1"]) el(id).disabled=false;
  function metric(key) {
    const ap=key==="average_precision";
    el("metric-ap").setAttribute("aria-pressed",String(ap));
    el("metric-f1").setAttribute("aria-pressed",String(!ap));
    const list=n("ol",undefined,"ranking-list");
    const rows=ap ? byAP : byF1;
    for (const row of rows) {
      const li=n("li",undefined,"rank-row"+(row.id===base.id?" base":""));
      const space=n("span",undefined,"bar-space");
      const bar=n("span",undefined,"bar-fill");
      space.setAttribute("aria-hidden","true");
      bar.style.width=(rows[0][key]>0 ? 100*row[key]/rows[0][key] : 0)+"%";
      space.append(bar); li.append(n("span",row.label,"rank-label"),space,n("span",f4(row[key]),"rank-val"));
      list.append(li);
    }
    el("ranking").replaceChildren(list);
    el("measure").textContent=ap
      ? "Average precision measures ranking across thresholds. Each bar is the mean of five fits on the same test split; longer is better."
      : "F1 balances precision and recall. These means use thresholds set on validation to target 1,000 alerts per million, not an equal test alert rate.";
  }
  el("metric-ap").onclick=()=>metric("average_precision"); el("metric-f1").onclick=()=>metric("f1");
  metric("average_precision");
}
function corrected(data) {
  sources("corrected_control",data);
  const wins=data.seeds.filter(r=>r.delta_ap>0).length;
  el("paired-desc").textContent="Mean validation AP rose from "+f4(data.means.reused_ap)+" to "+
    f4(data.means.recomputed_ap)+". The correction improved "+wins+" of "+data.seeds.length+
    " fits on the same "+fmt.format(data.sample_sizes.validation_events)+" records ("+
    data.sample_sizes.validation_positives+" labeled positives).";
  const vals=r=>[f4(r.reused_ap),f4(r.recomputed_ap),signed(r.delta_ap)];
  el("paired").append(table(["Seed","Control AP","Corrected AP","Difference"],
    [...data.seeds.map(r=>[r.seed,...vals(r)]),["Mean",...vals(data.means)]],true));
  const button=el("recalculate");
  button.disabled=data.verification_mode!=="per_event";
  el("recalc-status").textContent=button.disabled ? "Original per-event scores are unavailable." : "";
  button.onclick=async()=>{
    button.disabled=true;
    el("recalc-status").textContent="Reading saved event scores and checking audit receipts…";
    try {
      const response=await fetch("/api/recalculate/paired-validation",{cache:"no-store"});
      if (!response.ok) throw Error("Unavailable");
      const result=await response.json();
      el("recalc-status").textContent="Recalculated: "+fmt.format(result.unique_validation_events)+
        " shared events × "+result.seed_count+" seeds × 2 TGN variants. Mean AP "+
        f4(result.reused_ap)+" → "+f4(result.recomputed_ap)+" ("+Math.round(result.calculation_ms)+" ms).";
    } catch {
      el("recalc-status").textContent="Recalculation failed: the saved scores could not be verified.";
    } finally { button.disabled=false; }
  };
}
function flow(data) {
  sources("flow",data);
  const c=data.coverage;
  el("flow-desc").textContent="A separate retrospective test of "+
    fmt.format(data.sample_sizes.test_events)+" events with "+data.sample_sizes.test_labeled_positives+
    " labeled positives. This snapshot contains "+c.verified_focused+" of "+c.registered_focused+
    " planned runs; only audited entries are shown.";
  const select=el("flow-seed");
  const seeds=[...new Set(data.rows.map(r=>r.seed))].sort((a,b)=>a-b);
  seeds.forEach(seed=>{const o=n("option",String(seed));o.value=seed;select.append(o);});
  select.disabled=false;
  function change() {
    const rows=rank(data.rows.filter(r=>r.seed===Number(select.value)),"average_precision");
    el("flow").replaceChildren(table(cols,rows.map(cellRow)));
    el("flow-note").textContent=rows.length+" verified run"+(rows.length===1?"":"s")+
      " for seed "+select.value+". XGBoost uses supervised labels. GraphSAGE was not run in this matrix; absent entries are not zero.";
  }
  select.addEventListener("change",change);change();
}
function fusion(data) {
  sources("fusion",data);
  const s=data.summary, mean=s.mean;
  el("fusion-desc").textContent="The fixed 50:50 combination gained "+f4(mean.hybrid_minus_tgn_ap)+
    " absolute AP over corrected TGN, improving "+s.improved_seeds+" of "+s.seeds.length+
    " seeds on one retrospective validation slice. No weights were tuned.";
  const values=r=>[f4(r.corrected_tgn_ap),f4(r.pair_rarity_ap),f4(r.hybrid_ap),signed(r.hybrid_minus_tgn_ap)];
  el("fusion").append(table(["Seed","Corrected TGN AP","Rarity AP","Hybrid AP","Change vs TGN"],
    [...data.rows.map(r=>[r.seed,...values(r)]),["Mean",...values(mean)]],true));
}
function xgbFusion(data) {
  sources("xgb_fusion",data);
  const rows=rank(data.rows,"average_precision");
  el("xgb-desc").textContent=rows[0].label+" ranked first by average precision in this fixed comparison. "+
    "All three methods scored the same 250,050 test events, including 50 published positives.";
  el("xgb").append(table(["Method","AP","F1","Precision","Recall","Matched alerts","Unmatched alerts"],
    rows.map(r=>[...cellRow(r),r.true_alerts,r.false_alerts])));
}
async function show(study,target,renderer) {
  try {
    const response=await fetch("/api/evidence/"+study,{cache:"no-store"});
    if (!response.ok) throw new Error("The archived evidence could not be verified.");
    renderer(await response.json());
  } catch {
    el(target).replaceChildren(n("p","Evidence unavailable. Check the archived inputs and restart the launcher.","unavailable"));
  }
}
void show("benchmark","ranking",benchmark);
void show("corrected_control","paired-desc",corrected);
void show("fusion","fusion-desc",fusion);
void show("xgb_fusion","xgb-desc",xgbFusion);
void show("kev","kev-desc",data=>{
  sources("kev",data);
  el("kev-desc").textContent="Only Kev’s decision head was tuned. All three arms were scored on the same 104 balanced validation examples. The target is membership in a published annotation set, not attack detection.";
  el("kev").append(table(["Method","Validation AP"],rank(data.rows,"average_precision").map(r=>[r.label,f4(r.average_precision)])));
});
void show("flow","flow-desc",flow);
