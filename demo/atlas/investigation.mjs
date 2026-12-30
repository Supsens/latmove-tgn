// The investigation always shows the labeled sequence. The model may emit only a fragment.
const I={fixture:"v2",family:"DCOM",method:"tgn",seed:42,ref:"dcom-p0005",step:2,mode:"gate"};
const seconds=n=>n==null?"—":num(n)+" s";
function investigation(){
  const find=c=>c.method===I.method&&c.family===I.family&&c.seed===I.seed;
  const fixture=FAMILIES.fixtures.find(f=>f.id===I.fixture);
  const cell=fixture.cells.find(find);
  const reference=cell.references.find(r=>r.id===I.ref)||cell.references[0];
  I.ref=reference.id;
  const expanded=I.mode!=="gate";
  const paths=expanded?CONTEXT.cells.find(c=>c.fixture===fixture.id&&find(c))[I.mode==="peak"?"peak":"paths"]:cell.paths;
  const links=paths.filter(p=>p.truthIds.includes(reference.id)).sort((p,q)=>q.score-p.score);
  const recovered=new Set(links.flatMap(p=>p.edges.map(e=>e.id)));
  const segment=reference.edges.map(e=>recovered.has(e.id));
  const exact=links.some(path=>path.edges.length===reference.edges.length && path.edges.every((e,i)=>e.id===reference.edges[i].id));
  const tone=reference.edges.map((e,i)=>segment[i]?"linked":e.alert?"alerted":"skipped");
  return {fixture,cell,reference,links,segment,exact,tone,paths,expanded};
}
function traceMap(ref,tone){
  const n=ref.nodes.length, left=84, spacing=(1000-left*2)/(n-1);
  const colors={linked:"#70ebc3",alerted:"#f8bc66",skipped:"#8da3a7"};
  const position=i=>left+spacing*i;
  const elapsed=ref.edges.map(e=>e.time-ref.edges[0].time);
  function node(i) {
    const linked=tone[i]==="linked"||tone[i-1]==="linked";
    const color=linked?colors.linked:"#9fb5b8";
    const glyph=ref.nodes[i].startsWith("WS")?"monitor":"assets";
    return `<g transform="translate(${position(i)} 92)" class="station" data-time="${elapsed[Math.max(i-1,0)]}">
      ${linked?`<circle r="42" stroke="#70ebc3" stroke-width="1.3" opacity=".65"/>`:""}
      <circle r="35.5" stroke="${color}" fill="${linked?"#114d45":"#1a373e"}" stroke-width="2.5"/>
      <svg x="-19" y="-19" width="38" height="38" viewBox="0 0 24 24" stroke="#f5ffff" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${paths[glyph]}</svg>
      <text x="0" y="77" fill="#f8fffe" font-size="21" font-weight="630">${esc(ref.nodes[i])}</text>
      <text x="0" y="104" fill="#b7c8cc" font-size="16">${!i?"Origin":"+"+elapsed[i-1]+" s"}</text></g>`;
  }
  const compact=()=>{
    const positions=[[74,62],[272,62],[470,62],[470,254],[272,254],[74,254]];
    if(n===4)positions.splice(0,4,[74,62],[470,62],[470,254],[74,254]);
    if(n===5)positions[4][0]=74;
    return `<svg class="compact-trace" viewBox="0 0 544 ${n>3?371:176}" fill="none" text-anchor="middle" aria-hidden="true">
    ${ref.edges.map((e,i)=>{
      const [x,y]=positions[i],[X,Y]=positions[i+1],vertical=x===X,dir=X>x?1:-1;
      const c=colors[tone[i]],p=vertical?`M${x} ${y+105}V${Y-53}`:`M${x+dir*45} ${y}H${X-dir*55}`;
      const arrow=vertical?`M${X-8} ${Y-56}l8 12 8-12z`:`M${X-dir*59} ${Y-8}l${dir*14} 8 L${X-dir*59} ${Y+8}Z`;
      return `<g data-time="${elapsed[i]}"><path d="${p}" stroke="${c}" stroke-width="3.5" ${tone[i]==="linked"?"":'stroke-dasharray="7 5"'}/><path d="${arrow}" fill="${c}"/>
       <text fill="${c}" x="${vertical?x-72:(x+X)/2}" y="${vertical?y+131:y-13}" font-size="20">${e.score.toFixed(3)}</text></g>`;
    }).join("")}
    ${ref.nodes.map((_,i)=>node(i).replace(/translate\([^)]+\)/,"translate("+positions[i].join(" ")+")")).join("")}</svg>`;
  };
  return `<section aria-label="Labeled attack sequence and reconstructed steps" class="network trace">
   <div class="row"><h2>Held-out attack path <small>Simulation</small></h2>${btn("trace-replay","Replay sequence",icon("replay",19)+"Replay","quiet")}</div>
   <div class="trace-map">${compact()}<svg class="wide-trace" viewBox="0 0 1000 222" fill="none" text-anchor="middle" role="img" aria-label="${esc(ref.nodes.join(" to "))}">
     ${ref.edges.map((e,i)=>{
       const x=position(i)+45,y=position(i+1)-47,c=colors[tone[i]];
       return `<g data-time="${elapsed[i]}" class="connection">
       <path d="M${x} 92H${y-5}" stroke="${c}" stroke-width="${tone[i]==="linked"?4:2.5}" ${tone[i]!=="linked"?'stroke-dasharray="8 5"':""}/>
       <path d="M${y-12} 84l15 8-15 8 3-8z" fill="${c}"/>
       <text x="${(x+y)/2}" y="69" font-size="18" font-weight="560" fill="${c}">${e.score.toFixed(3)}</text></g>`;
     }).join("")}
     ${ref.nodes.map((_,i)=>node(i)).join("")}
    </svg></div>
    <div class="trace-key"><span>Linked</span><span>Alert only</span><span>Below cutoff</span></div>
    <div class="player">${btn("trace-play","Play sequence",icon("play",18),"quiet",'id="play"')}
    <div class="time-input"><div class="ticks">${elapsed.map(t=>`<i style="left:${100*t/elapsed.at(-1)}%"></i>`).join("")}</div><input id="trace-seek" type="range" aria-label="Elapsed simulation seconds" min="0" max="${elapsed.at(-1)}" value="${elapsed.at(-1)}">
    </div><output id="trace-time">${seconds(elapsed.at(-1))}</output></div></section>`;
}
function traceSeek(t){
  const slider=$("trace-seek");slider.value=t;
  for (const node of document.querySelectorAll(".trace [data-time]")) node.style.opacity=Number(node.dataset.time)<=t?1:.2;
  $("trace-time").textContent=seconds(t);
  for (const row of document.querySelectorAll("[data-step]"))row.classList.toggle("future",Number(row.dataset.at)>t);
}
function tracePlay(restart){
  if(frame&&!restart){stopAnimation();return;}
  stopAnimation();
  const slider=$("trace-seek"),end=+slider.max,start=restart||slider.value===slider.max?0:+slider.value;
  const begin=performance.now();
  $("play").innerHTML=icon("pause",18);$("play").setAttribute("aria-label","Pause sequence");
  const tick=t=>{
    const pos=Math.min(end,Math.floor(start+(t-begin)*end/5200));
    traceSeek(pos);
    if(pos===end)stopAnimation();else frame=requestAnimationFrame(tick);
  };
  frame=requestAnimationFrame(tick);
}
function tracePanel({reference:r,links,segment,exact,expanded}) {
  const n=segment.filter(Boolean).length;
  return `<aside class="panel verdict"><div class="row"><h2>Path evidence</h2><b class="${exact?"yes":"partial"}">${exact?"Exact":n?"Partial":"Missed"}</b></div>
    <div class="fraction"><strong>${n} of ${r.edges.length}</strong> steps linked</div>
    <dl><div><dt>Event alerts</dt><dd>${r.edges.filter(e=>e.alert).length} / ${r.edges.length}</dd></div>
    <div><dt>First alert delay</dt><dd>${seconds(r.alertDelay)}</dd></div>
    <div><dt>Best path score</dt><dd>${links.length?links[0].score.toFixed(4):"—"}</dd></div></dl>
    ${btn("inspect-path","Inspect path","Inspect path "+icon("ne",18),"solid")}</aside>`;
}
function caseTable({cell,reference:r,tone}){
  return `<section class="panel section sequence"><div class="row"><h2>Event sequence</h2>
    <div class="controls"><label for="ref">Case</label>${select("ref","Reference case",cell.references.map(a=>[a.id,a.id]),r.id)}</div></div>
    <div class="seq-head"><span>Step</span><span>Elapsed</span><span>Source to destination</span><span>Protocol</span><span>Risk · cut ${cell.threshold.toFixed(3)}</span><span>Decision</span></div>
    ${r.edges.map((e,i)=>`<button class="seq-row ${tone[i]}" data-step="${i}" data-at="${e.time-r.edges[0].time}" aria-pressed="${i===I.step}">
      <span>${pad(i+1)}</span><span>${seconds(e.time-r.edges[0].time)}</span><span class="chain mono">${chain([e.from,e.to])}</span>
      <span>${esc(e.protocol)}</span><span class="risk mono">${e.score.toFixed(3)}<i><b style="width:${e.score*100}%"></b><u style="left:${cell.threshold*100}%"></u></i></span>
      <span>${tone[i]==="linked"?e.alert?"Linked alert":"Linked below cutoff":e.alert?"Alert only":"Below cutoff"}</span></button>`).join("")}
    <div class="note" id="step-detail" aria-live="polite">${stepDetail()}</div></section>`;
}
function stepDetail(){
  const {reference,cell,tone,expanded}=investigation();
  const e=reference.edges[I.step], sym=cell.semantics==="inclusive"?"≥":">";
  const reason=tone[I.step]==="linked"?(expanded?"A same-principal candidate in the five reviewed paths contains this record.":"The path builder connected this alert to another event in time order."):
    e.alert?"The event raised an alert but was absent from the emitted paths.":"The event did not cross the alert cutoff.";
  return `<b>Step ${I.step+1}</b> · ${esc(e.id)} · ${esc(e.logon)} · ${e.success?"Success":"Failure"} &nbsp; ${reason} The validation rule is risk ${sym} ${cell.threshold.toFixed(6)}.`;
}
function familyResults(fixture){
  const aggregate=fixture.summary.filter(s=>s.family===null&&s.seed===null);
  const byFamily=fixture.summary.filter(s=>s.method===I.method&&s.seed===null&&s.family);
  function rows(entries,byMethod){
    return entries.map(s=>{
      const m=s.metrics;
      const label=byMethod?FAMILIES.methods.find(a=>a.id===s.method).label:s.family;
      return `<tr><th>${esc(label)}</th><td>${m.f1.toFixed(3)}</td><td>${pct(m.fpr,1)}</td><td>${seconds(m.delay)}</td><td>${m.detected} / ${m.paths}</td><td>${m.touched} / ${m.paths}</td><td>${m.exact} / ${m.paths}</td></tr>`;
    }).join("");
  }
  const header=`<th>Event F1</th><th>FPR</th><th>Delay</th><th>Any alert</th><th>Path touched</th><th>Exact</th>`;
  return `<section class="panel section"><div class="row"><h2>Held-out family results</h2>${btn("mixed","Review mixed stream","Review mixed stream "+icon("arrow",16),"outline")}</div>
    <p class="context-note">AuthChain ${fixture.id} is a simulation. DCOM, PassTheHash, SSH and WMI were withheld from fitting and validation. Each method replays the same 120 reference paths across three seeds, one family at a time. Each held-out name shares observed sign-in types with training. Path review uses a separate timeline mixing all four families.</p>
    <div class="scroll"><table><thead><tr><th>Model</th>${header}</tr></thead><tbody>${rows(aggregate,true)}</tbody></table></div>
    <p class="context-note">Delay is the median time to the first true alert among detected paths. A touch needs at least one reference event inside an emitted chain. Exact recall requires every event ID in order. The table uses the original alert cutoff and pools repeated evaluations.</p>
    <details><summary>Break down ${FAMILIES.methods.find(a=>a.id===I.method).label} by family</summary>
    <div class="scroll"><table><thead><tr><th>Family</th>${header}</tr></thead><tbody>${rows(byFamily,false)}</tbody></table></div>
    <p>Each family has 30 distinct reference paths. FPR divides false event alerts by labeled benign events. Counts across seeds describe model variation on repeated cases.</p></details>
  </section>`;
}
function inspectPath(){
  const {reference:r,cell,links,expanded,paths:emitted}=investigation();
  modal("Path reconstruction",`<p><b>${esc(r.id)} · AuthChain ${I.fixture}</b> · Simulated ${esc(I.family)} · Seed ${I.seed}</p>
  <p>The diagram shows the labeled sequence. Only the steps marked in green appear in the predictions. A correct overlap does not establish complete path recovery.</p>
  <h3>${links.length} matching prediction${links.length===1?"":"s"}</h3>
  ${links.length?links.map(l=>`<div class="prediction"><b class="chain">${chain(l.nodes)}</b><p>${esc(l.id)} · score ${l.score.toFixed(6)}</p>
  <code>${esc(l.edges.map(e=>e.id).join(" → "))}</code></div>`).join(""):"<p>No predicted chain contained an event from this reference.</p>"}
  <p>${expanded?"The five highest-scoring same-principal paths are reviewed without an event cutoff. Principal continuity is unusually strong in this simulator.":"The original search links two to five alerts through shared hosts, with strictly increasing times, at most 1,800 seconds between steps and no repeated host. It retains a beam of 20."} ${I.mode==="peak"?"This rule ranks by the highest edge score in a path.":"Each path score is the geometric mean of its edge scores."}</p>
  <details><summary>All ${emitted.length} predictions in this run</summary>${emitted.map(l=>`<p class="chain mono">${chain(l.nodes)}</p><small>Score ${l.score.toFixed(4)} · ${l.truthIds.length?esc(l.truthIds.join(", ")):"No reference overlap"}</small>`).join("")||"<p>No path emitted.</p>"}</details>
  <details><summary>Event decisions for this case</summary>
    <p>Cutoff ${cell.threshold.toFixed(8)} · ${cell.semantics}</p>
    <table><thead><tr><th>Event</th><th>Time</th><th>Risk</th><th>Alert</th></tr></thead><tbody>
    ${r.edges.map(e=>`<tr><td>${esc(e.id)}</td><td>${e.time}</td><td>${e.score.toFixed(6)}</td><td>${e.alert?"Yes":"No"}</td></tr>`).join("")}</tbody></table></details>`);
}
function renderInvestigation(){
  const info=investigation(),r=info.reference;
  I.step=Math.max(0,Math.min(I.step,r.edges.length-1));
  return `<div class="heading investigation"><h1>Multi-stage investigation</h1><div class="controls">
  ${select("fixture","Simulation",FAMILIES.fixtures.map(f=>[f.id,"AuthChain "+f.id]),I.fixture)}
  ${select("family","Held-out family",FAMILIES.families.map(f=>[f,f]),I.family)}
  ${select("method","Detector",FAMILIES.methods.map(m=>[m.id,m.label]),I.method)}
  ${select("seed","Seed",FAMILIES.seeds.map(n=>[n,"Seed "+n]),I.seed)}</div></div>
  <div class="focus primary">${traceMap(r,info.tone)}${tracePanel(info)}</div>
  ${caseTable(info)}
  ${CONTEXT?contextPanel(info):""}
  ${familyResults(info.fixture)}
  ${comparePanel()}`;
}
function contextPanel(info){
  const c=CONTEXT.cells.find(d=>d.fixture===I.fixture&&d.family===I.family&&d.method===I.method&&d.seed===I.seed);
  return `<section class="panel section"><div class="row"><h2>Path reconstruction rule</h2>
  ${select("mode","Path reconstruction rule",[["gate","Link alerts"],["context","Same principal · mean"],...(I.method==="tgn"?[["peak","Same principal · peak"]]:[])],I.mode)}</div>
  <p class="context-note">In this run, linking alerts recovered ${info.cell.metrics.exact} of 30 complete paths. Reviewing the five same-principal paths ranked by ${I.mode==="peak"?"peak risk":"geometric mean risk"} recovered ${(I.mode==="peak"?c.peak:c.paths).filter(t=>t.exact).length}. Switching the rule changes the green links in the diagram. Event scores stay fixed.</p>
  <p class="muted">Each review now covers a whole chain. The simulator keeps a consistent account on each attack path and separates benign accounts from malicious ones. A simple timing rule performs strongly under those conditions.</p>
  <details><summary>Compare five-path review rules across all families</summary>
  <p>Each rule reviews five candidate chains per family and seed, for 60 reviews per simulation. Random selection gives a reference expectation of ${CONTEXT.summary.find(s=>s.fixture===I.fixture&&s.group==="principal"&&s.method==="tgn").randomExpected.toFixed(2)} exact matches.</p>
  <div class="scroll"><table><thead><tr><th>Same-principal rule</th><th>Events reviewed</th><th>Exact / 360</th></tr></thead><tbody>
  ${CONTEXT.summary.filter(s=>s.fixture===I.fixture&&s.group==="principal").map(s=>`<tr><th>${({tgn:"TGN geometric mean",peak:"TGN peak risk",shortest:"Shortest mean gap",gru:"GRU",graphsage:"GraphSAGE",xgboost:"XGBoost"})[s.method]}</th><td>${s.edgeReviews}</td><td>${s.exact}</td></tr>`).join("")}</tbody></table></div></details></section>`;
}
