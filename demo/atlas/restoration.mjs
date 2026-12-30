const R={seed:42,period:0,id:""};
let routeWidth=60;
function routeResult(){
  const data=ROUTE.sensitivity.find(r=>r.padding_s===routeWidth);
  const hops=ROUTE.windows.map((w,i)=>`<div><b class="chain">${chain([w.source,w.destination])}</b>
    <small>${w.action_utc} – ${w.callback_utc} UTC</small>
    <div><span>NTLM</span><strong>${data.ntlm.matches[i]}</strong></div>
    <div><span>TCP</span><strong>${data.tcp.matches[i]}</strong></div></div>`).join("");
  return `<div class="hop-grid">${hops}</div>
  <p>At ±${routeWidth} seconds, successful NTLM records cover <b>${data.ntlm.covered_hops} of 3</b> hops and completed TCP connections cover <b>${data.tcp.covered_hops} of 3</b>. The TCP records permit <b>${data.tcp.compatible_triples} complete event triples</b> on the documented route.</p>
  <p class="context-note">Only the timing and the ordered host pairs are checked. Multiple rows on one hop can create several plausible sequences. The report provides no unique reference event IDs for these steps.</p>`;
}
function routePanel(){
  return `<section class="panel section route-study"><div class="row"><h2>Can the sensors see all three hops?</h2>
    ${select("route-window","Window padding per side",ROUTE.sensitivity.map(t=>[t.padding_s,"±"+t.padding_s+" seconds"]),routeWidth)}</div>
  <p><a class="link" href="https://arxiv.org/abs/2008.09192" target="_blank" rel="noopener noreferrer">PicoDomain ${icon("ne",15)}</a> · Controlled exercise · ${esc(ROUTE.date_utc)}. Compare sign-ins and connections along the operator’s route. Each window runs from the recorded action to its callback, with the selected margin on both sides.</p>
  <div id="route-result" aria-live="polite">${routeResult()}</div></section>`;
}
function changeRestoration(id,value){
  if(id==="stream-seed")R.seed=+value;
  if(id==="stream-period")R.period=+value;
  if(id==="stream-id")R.id=value;
  $("stream").outerHTML=renderRestoration();
  $(id).focus({preventScroll:true});
}
function scatter(points,cut){
  const x=n=>56+358*n, y=n=>380-358*n;
  const c=points.find(t=>t.id===R.id);
  const ticks=[0,.25,.5,.75,1];
  return `<svg viewBox="0 0 442 437" role="img" aria-label="Each dot is one tagged event. The horizontal axis shows the sampled score. The vertical axis shows the restored score. Dashed lines mark the cutoff.">
  <rect x="56" y="22" width="358" height="358" fill="#f6f9fa"/>
  <rect x="${x(cut)}" y="${y(cut)}" width="${358*(1-cut)}" height="${358*cut}" fill="#fff2e3"/>
  <rect x="${x(cut)}" y="22" width="${358*(1-cut)}" height="${358*(1-cut)}" fill="#ddf5ed"/>
  ${ticks.map(t=>`<path d="M56 ${y(t)}H414 M${x(t)} 22V380" stroke="#d3dde0"/><text x="47" y="${y(t)+4}" text-anchor="end">${t}</text>
    <text x="${x(t)}" y="401" text-anchor="middle">${t}</text>`).join("")}
  <path d="M56 380L414 22" stroke="#82959b" fill="none"/>
  <path d="M${x(cut)} 22V380 M56 ${y(cut)}H414" stroke="#344b51" stroke-dasharray="5 4"/>
  ${points.map(t=>`<circle data-stream-dot="${esc(t.id)}" cx="${x(t.score)}" cy="${y(t.other.score)}" r="5.5" stroke="white" stroke-width="1.3" fill="${t.other.hit?"#007866":t.hit?"#bd5400":"#647887"}"><title>${esc(t.id)} · ${t.score.toFixed(4)} → ${t.other.score.toFixed(4)}</title></circle>`).join("")}
  <circle cx="${x(c.score)}" cy="${y(c.other.score)}" r="10" stroke="#122e42" stroke-width="2" fill="none" pointer-events="none"/>
  <text x="237" y="426" text-anchor="middle">Score with sampled history</text>
  <text transform="translate(13 202) rotate(-90)" text-anchor="middle">Score with restored history</text></svg>`;
}
function renderRestoration(){
  const subset=R.period?STREAM.shifts.filter(t=>t.start===R.period):STREAM.pooled;
  const rows=STREAM.arms.map(arm=>subset.find(t=>t.seed===R.seed&&t.arm===arm));
  const tags=STREAM.tags.filter(t=>t.seed===R.seed&&(!R.period||t.start===R.period));
  const points=tags.filter(t=>t.arm==="sampled").map(t=>({...t,other:tags.find(x=>x.id===t.id&&x.arm==="history")}));
  const lost=points.filter(t=>t.hit&&!t.other.hit);
  const gained=points.filter(t=>!t.hit&&t.other.hit);
  if(!points.some(r=>r.id===R.id))R.id=(lost[0]||points[0]).id;
  const controls=STREAM.shifts.filter(t=>t.seed===R.seed&&t.arm==="sampled").sort((a,b)=>a.start-b.start);
  const labels=["Sampled","History restored","Entire prefix"];
  const focus=points.find(r=>r.id===R.id);
  const rank=t=>num(R.period?t.shift_rank:t.last_rank);
  return `<section class="panel section" id="stream">
    <div class="row"><h2>What changes when missing logins return?</h2><div class="controls">
    ${select("stream-period","Shift prefix",[[0,"All seven prefixes"],...controls.map((r,i)=>[r.start,"Prefix "+(i+1)+" · day "+Math.floor(r.start/86400)])],R.period)}
    ${select("stream-seed","Sign-in model seed",STREAM.seeds.map(s=>[s,"Seed "+s]),R.seed)}</div></div>
    <p>The supervised sign-in model starts each interval with an empty history. First we restore prior activity for the same ${num(rows[0].rows)} sign-ins. Then we score every recorded login in the interval${R.period?"":"s"}. The cutoff stays at ${rows[0].threshold.toFixed(5)}.</p>
    <div class="scroll"><table><thead><tr><th>Replay</th><th>Events scored</th><th>Tags found</th><th>All alerts</th><th>Average precision</th><th>Median tag rank</th></tr></thead>
    <tbody>${rows.map((r,i)=>`<tr><th>${labels[i]}</th><td>${num(r.rows)}</td><td>${r.hits} / ${r.tags}</td><td>${num(r.alerts)}</td><td>${r.ap.toFixed(7)}</td><td>${num(r.median_rank)}</td></tr>`).join("")}</tbody></table></div>
    <div class="restore-detail"><div>${scatter(points,rows[0].threshold)}</div>
    <div><h3>${lost.length} alerts lost · ${gained.length} gained</h3>
    <p>Each point represents one tag. Orange marks alerts lost after restoring history. Green marks alerts with restored history. Gray marks tags missed in both runs.</p>
    <p>Dashed lines show the cutoff. Scores below the diagonal fell. Select a point or event ID to compare its ranks.</p>
    <div class="row"><label for="stream-id">Tagged event</label>${select("stream-id","Tagged event",points.map(t=>[t.id,t.id]),R.id)}</div>
    <div class="scroll"><table><thead><tr><th>Replay</th><th>Score</th><th>Rank</th></tr></thead>
    <tbody>${STREAM.arms.map((a,i)=>{const t=tags.find(r=>r.arm===a&&r.id===focus.id);return `<tr><th>${labels[i]}</th><td>${t.score.toFixed(5)}</td><td>${rank(t)}</td></tr>`;}).join("")}</tbody></table></div>
    <small>Ties use the last rank. The two restored runs share identical scores for the same event.</small></div></div>
    <p class="context-note">The intervals start at eight-hour shift boundaries and end at each shift’s last archived tag. They were selected using tag times. These counts cannot estimate daily workload or precision in deployment. The continuous benchmark above uses a different checkpoint and history.</p></section>`;
}
document.addEventListener("click",e=>{
  const id=e.target.closest("[data-stream-dot]")?.dataset.streamDot;
  if(id)changeRestoration("stream-id",id);
});
