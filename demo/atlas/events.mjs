const keys=Object.keys(models);
const ink={graph:"#00796b",history:"#1879e2",broad:"#d86400"};
function stepChart(){
  const x=k=>66+1.4*k, y=n=>268-4.85*n;
  const k=S.budget;
  const axis=Array.from({length:11},(_,i)=>i*5);
  return `<svg viewBox="0 0 790 320" role="img" aria-label="Tagged sign-ins retrieved at one to five hundred reviews" id="chart">
    ${axis.map(n=>`<path d="M66 ${y(n)}H766" stroke="#d7dfe6"/><text x="54" y="${y(n)+5}" text-anchor="end">${n}</text>
    <text x="${x(n*10)}" y="289" text-anchor="middle">${n*10}</text>`).join("")}
    <text x="414" y="315" text-anchor="middle">Reviews</text>
    <text x="-145" y="17" text-anchor="middle" transform="rotate(-90)">Tagged events</text>
    <path d="M66 25.5V268H766" stroke="#283945" fill="none"/>
    ${keys.map(m=>{
      let d="M66 268",prev=0;
      for (const p of LANL.points.slice(0,500)) {
        if(prev===p[m].hits) continue;
        d+="H"+x(p.k)+"V"+y(p[m].hits);
        prev=p[m].hits;
      }
      return `<path d="${d}H766" stroke="${ink[m]}" fill="none" stroke-width="3" stroke-linejoin="round"/>`;
    }).reverse().join("")}
    <g id="cursor" transform="translate(${x(k)} 0)">
      <path d="M0 25V268" stroke="#596a78" stroke-dasharray="5 4" stroke-width="1.8"/>
      ${keys.map(m=>`<circle id="focus-${m}" cx="0" cy="${y(LANL.points[k-1][m].hits)}" r="6" stroke="${ink[m]}" stroke-width="3" fill="white"/>`).join("")}
    </g></svg>`;
}
function chartStats(point){
  return `<table class="legend"><thead><tr><th>Model</th><th>Tagged<br>at ${point.k}</th><th>With prior<br>link*</th><th>Recall<br>of 50</th></tr></thead>
  <tbody>${keys.map(m=>`<tr><th><span class="dot" style="background:${ink[m]}"></span>${models[m]}</th><td>${point[m].hits}</td><td>${point[m].covered}</td><td>${pct(point[m].hits,50)}</td></tr>`).join("")}</tbody></table>
  <p class="muted">*An earlier sign-in can connect to only 10 of 50 tagged events in the audited shift prefixes. The event labels do not establish which sign-ins belong together.</p>`;
}
function overlap(point){
  const p=point["graph_"+S.compare], label=S.compare==="history"?"History":"Broader";
  const entries=[["Both",p.both],["Graph only",p.graphOnly],[label+" only",p.otherOnly],["Neither",p.neither]];
  return `<div class="overlap">${entries.map(([text,n],i)=>`<div class="seg s${i}" style="flex-grow:${n}" title="${text} · ${n} events"></div>`).join("")}</div>
  <div class="key">${entries.map(([text,n],i)=>`<span><i class="s${i}"></i>${text} <b>${n}</b></span>`).join("")}</div>
  <p>The two queues share <b>${p.sharedReviews} of ${point.k} reviews</b>, including ${p.both} tagged events. The graph retrieves ${p.graphOnly} additional tags, while the ${models[S.compare].toLowerCase()} retrieves ${p.otherOnly} other tags.</p>
  <p class="muted">Scores tied at the cutoff use ascending SHA-256 digests of event IDs. The possible tag counts across tie orders are ${bounds(point.graph)} for the graph and ${bounds(point[S.compare])} for the tree.</p>`;
}
function bounds(v){return v.min===v.max?String(v.min):v.min+"–"+v.max;}
function tagMap(){
  const t=LANL.tags[S.tag];
  return `<div class="matrix">${LANL.tags.map((d,i)=>{
    const category=(d.graph<=S.budget ? 0 : 2)+(d[S.compare]<=S.budget?0:1);
    return `<button aria-label="Tag ${i+1}, event ${esc(d.id)}" aria-pressed="${S.tag===i}" data-tag="${i}" class="s${category}">${pad(i+1)}${d.covered?"<i></i>":""}</button>`;
  }).join("")}</div>
  <div class="tag-detail"><div><b>Event ${esc(t.id)}</b> · day ${t.day} <span class="chain mono">${chain([t.source,t.destination])}</span></div>
  <div>${keys.map(m=>`<span>${models[m]} <b>#${num(t[m])}</b></span>`).join("")}</div>
  <p>${t.covered?`The nearest eligible incoming record is ${esc(t.previousId)}, ${num(t.gapSeconds)} seconds earlier. This could form a pair, but the release gives no causal link.`:"No eligible incoming record was found in the audited shift prefix."}</p></div>`;
}
function renderEvents() {
  const point=LANL.points[S.budget-1], sc=LANL.sourceControl;
  return `<div class="heading subtitle"><h1>Event ranking</h1>
    <p>${num(LANL.events)} sign-ins · ${LANL.positives} annotated events · Enriched LANL test partition · Archived sign-in model</p><button class="link" data-act="to-stream">Inspect restored history ↓</button></div>
    <section class="panel section"><div class="row"><h2>Matched review budget</h2>${stepper("reviews","Reviews",S.budget,500)}</div>
    <div class="chart-layout"><div>${stepChart()}</div><div id="legend">${chartStats(point)}</div></div>
    <div class="slider"><label for="budget">Review budget</label><input id="budget" type="range" min="1" max="500" value="${S.budget}">
    <output id="budgetLabel">${S.budget} / 500 reviews</output></div></section>
    <section class="panel section"><div class="row"><h2>Which events overlap?</h2>
    <div class="controls"><label for="compare">Compare with</label>${select("compare","Compare with",[["history","History tree"],["broad","Broader tree"]],S.compare)}</div></div>
    <div id="overlap">${overlap(point)}</div>
    <details><summary>Explore the 50 tagged events</summary><p>Each tile represents one tag. Colors follow the overlap key. A dot marks an eligible earlier link. Choose a tile to compare its ranks.</p>
    <div id="tiles">${tagMap()}</div></details></section>
    <section class="panel section source-test"><h2>How much does host recurrence explain?</h2>
    <p>A retrospective check kept only the ${sc.trainSources} source hosts tagged during training. On the enriched test partition it selected <strong>${sc.testReviews} sign-ins containing all ${sc.testHits} tags</strong>. No tagged test source was new. This limits claims about transfer to new hosts and leaves open which signals the models learned.</p>
    <p>In seven windows chosen around known tags, that rule selected ${num(sc.sampledPrefixReviews)} of ${num(sc.sampledPrefixEvents)} sampled rows. Restoring the full prefixes raised workload to <b>${num(sc.fullPrefixReviews)} of ${num(sc.fullPrefixEvents)} rows</b>. These windows cannot estimate routine operational precision.</p></section>${renderRestoration()}`;
}
function updateBudget(n) {
  S.budget=Math.min(500,Math.max(1,Math.round(n)));
  const p=LANL.points[S.budget-1];
  $("cursor").setAttribute("transform","translate("+(66+1.4*S.budget)+" 0)");
  for (const m of keys) $("focus-"+m).setAttribute("cy",268-4.85*p[m].hits);
  $("legend").innerHTML=chartStats(p);
  $("reviews-value").textContent=S.budget;
  $("budget").value=S.budget;
  $("budgetLabel").textContent=S.budget+" / 500 reviews";
  $("overlap").innerHTML=overlap(p);
  $("tiles").innerHTML=tagMap();
  document.querySelector('[data-act="reviews-down"]').disabled=S.budget===1;
  document.querySelector('[data-act="reviews-up"]').disabled=S.budget===500;
}
