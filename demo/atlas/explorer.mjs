function view() {
  const own = S.capture==="own";
  const capture=own?S.own:ATLAS.captures.find(c=>c.id===S.capture);
  const block=capture.blocks[S.block], pos=ATLAS.caps.indexOf(S.cap);
  const rank=p=>p.ranks[S.arm][pos];
  const queue=block.pairs.filter(p=>rank(p) && rank(p)<=S.k).sort((a,b)=>rank(a)-rank(b));
  const misses=block.pairs.filter(p=>p.truth && (!rank(p)||rank(p)>S.k))
    .sort((p,q)=>(rank(p)??Infinity)-(rank(q)??Infinity)||p.a-q.a);
  const records=S.misses?misses:queue;
  S.index=Math.min(S.index,records.length-1);
  return {own,capture,block,queue,misses,rank,records,p:records[S.index]};
}
function network(labels) {
  const node=(x,i)=>`<g transform="translate(${x} 147)" class="node n${i}">
    ${i===1?`<circle r="82" stroke="#34ffcf" stroke-width="1.6" stroke-dasharray="52 21 34 43 65 30 40 48 64 52 35 33" class="radar"/>
    <circle r="90" stroke="#06a889" stroke-width=".9" stroke-dasharray="40 230 60 236"/>`:""}
    <circle class="ring" r="${i===1?68:56}"/><circle class="core" r="${i===1?54:45}"/>
    <g stroke="#f2fffd" stroke-width="2.5">${[-18,-6,6].map(y=>`<rect x="-18" y="${y}" width="36" height="12" rx="4"/><circle cx="10" cy="${y+6}" r="1.65" fill="white" stroke="none"/>`).join("")}</g>
  </g>`;
  return `<section class="network" aria-label="Authentication path schematic">
    <div class="row"><h2>Authentication path</h2>${btn("replay","Replay",icon("replay",21)+"Replay","quiet")}</div>
    <div class="map">
    <svg aria-hidden="true" viewBox="0 0 1000 250" class="net" fill="none">
      <defs><marker id="arrowhead" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="#8affdc"/></marker></defs>
      <path d="M247 147H418" class="edge edge1"/><path d="M568 147H740" class="edge edge2"/>
      ${node(190,0)}${node(500,1)}${node(810,2)}
    </svg>
    <div class="labels">${labels.map((v,i)=>`<div><strong title="${esc(v)}">${esc(v)}</strong><small>${["Source","Relay","Destination"][i]}</small></div>`).join("")}</div></div>
    <div class="player">${btn("play","Play animation",icon("play",23),"quiet",'id="play"')}
    <div class="track"><i></i><i></i><input type="range" aria-label="Replay position" min="0" max="1000" value="1000" id="seek"></div>
    <output id="elapsed">${ms(view().p.gapNs)}</output></div></section>`;
}
let frame=0;
function stopAnimation(){
  if(frame)cancelAnimationFrame(frame);
  frame=0;
  if($("play")){ $("play").innerHTML=icon("play",23); $("play").setAttribute("aria-label","Play animation"); }
}
function seek(progress){
  $("seek").value=Math.round(progress*1000);
  const map=document.querySelector(".network");
  map.style.setProperty("--progress",progress*100+"%");
  for(const [sel,start] of [[".n1",.23],[".edge1",0],[".n2",.63],[".edge2",.38]]) {
    map.querySelector(sel).style.opacity=.22+.78*Math.max(0,Math.min(1,(progress-start)*5));
  }
  $("elapsed").textContent=ms(view().p.gapNs*progress);
}
function replay(restart) {
  if(frame && !restart){ stopAnimation();return; }
  stopAnimation();
  const start=restart||$("seek").value==="1000"?0:Number($("seek").value)/1000;
  const stamp=performance.now(), duration=2600;
  $("play").innerHTML=icon("pause",23);
  $("play").setAttribute("aria-label","Pause animation");
  function tick(now) {
    const portion=Math.min(1,start+(now-stamp)/duration);
    seek(portion);
    if(portion>=1) stopAnimation(); else frame=requestAnimationFrame(tick);
  }
  frame=requestAnimationFrame(tick);
}
function evidence(events,p) {
  const a=events[p.a],b=events[p.b];
  const date=e=>BigInt(a.time)/86400000000000n===BigInt(b.time)/86400000000000n?"":new Date(Number(BigInt(e.time)/1000000n)).toISOString().slice(0,10)+" ";
  return `<section class="panel evidence">
    <div class="row"><h2>Pair evidence</h2>${status(p)}</div>
    <div class="hops">${[a,b].map((e,i)=>`<div class="hop"><span>${i+1}</span><div>
      <b class="chain">${chain([e.from,e.to])}</b>
      <time title="UTC">${date(e)}${tod(e)}</time><code>${esc(e.principal??"Unknown")}</code></div></div>`).join("")}</div>
    <div class="receipt"><b>Completion receipt</b>
      ${p.truth ? `<div class="row"><code>${esc(a.tx)}</code>${btn("copy","Copy transaction ID",icon("copy",21),"quiet")}</div>` :
      `<p>${p.truth===null?"No receipts in local input.":"The two requests belong to different transactions."}</p>`}
      ${btn("inspect","Inspect records","Inspect records "+icon("ne",19),"link")}</div>
    </section>`;
}
function tableHeader(){return `<div class="queue-labels" aria-hidden="true"><span>Rank</span><span>Service path</span><span>Gap</span><span>${S.arm==="gap"?"Gap (ns)":"Score"}</span><span>Receipt</span></div>`;}
function renderPaths() {
  const {capture,block,queue,misses,p,rank,records,own}=view(), events=block.events;
  const options=ATLAS.captures.map(c=>[c.id,c.id==="holdout"?"Holdout":"Set "+c.routes+" · "+(c.id.endsWith("slow")?"Slow":"Fast")]);
  if(S.own) options.push(["own","Local log"]);
  options.push(["import","Score a log…"]);
  const arms=ATLAS.arms.filter(m=>!own || ["local","gap"].includes(m.id));
  const order=S.block+1;
  return `<div class="heading"><h1>Path explorer</h1><div class="controls">
    <label for="capture">Capture</label>${select("capture","Capture",options,S.capture)}<i></i>
    <span>Block &nbsp;<b class="mono">${pad(order)} / ${pad(capture.blocks.length)}</b></span>
    ${btn("prev","Previous block",icon("back",20),"outline",order===1?"disabled":"")}
    ${btn("next","Next block",icon("arrow",20),"outline",order===capture.blocks.length?"disabled":"")}
    </div></div>
    ${own?`<div class="banner">Local log · ${events.length} events · ${num(block.candidates)} proposals · No reference labels ${btn("remove","Clear local log","Clear log","link")}</div>`:""}
    <div class="focus" id="selection">${network(route(events,p))}${evidence(events,p)}</div>
    <section class="panel queue">
      <div class="row tools"><h2>${S.misses?"Missed transactions":"Review queue"}</h2><div class="controls">
        ${select("arm","Ranking method",arms.map(a=>[a.id,names[a.id]]),S.arm)}
        ${select("cap","Route policy",[[1,"One per route"],[0,"Allow repeats"]],S.cap)}<i></i>
        ${stepper("budget","Budget",S.k,10)}
      </div></div>
      ${S.misses?`<p>Receipt-linked pairs outside the queue. A dash means a different pair represented this route. Exports always contain the review queue.</p>`:""}
      ${tableHeader()}
      <div class="records">${records.map((r,i)=>`<button class="record" data-row="${i}" aria-pressed="${i===S.index}">
        <span class="mono">${rank(r)??"—"}</span><span class="chain mono">${chain(route(events,r))}</span>
        <span class="mono">${ms(r.gapNs)}</span><span class="mono">${S.arm==="gap"?r.gapNs:asScore(r,S.arm)}</span>${status(r)}</button>`).join("")}</div>
      <div class="queue-bottom row"><span>${own ? "Unverified ranking scores · Trained on short controlled captures" : `${queue.filter(p=>p.truth).length} of ${queue.length} reviews matched · ${misses.length} of 32 transactions missed`}</span>
      ${own?"":btn("misses","Toggle missed transactions",S.misses?"Back to review queue":"Inspect misses","link")}</div>
    </section>
    ${own?"":comparison(capture,arms)}
    <div class="local row"><div><h2>Score an authentication log</h2><p>Rank one block of anonymized sign-ins in this browser. Records stay in memory until you clear them or close the page.</p></div>
      ${btn("import","Score a log",icon("upload",19)+"Score a log","solid")}</div>`;
}
function comparison(capture,arms) {
  const curve=(c,arm)=>c.curves.find(q=>q.arm===arm && q.cap===S.cap && q.k===S.k);
  const c=curve(capture,S.arm);
  const suite=ATLAS.captures.filter(s=>s.id!=="holdout");
  return `<section class="panel section"><div class="row"><h2>Across all 12 blocks</h2>
  <span class="muted">${esc(capture.label)} · ${num(c.reviews)} reviews</span></div>
  <div class="split">
    <div class="bars">${arms.map(arm=>{
      const v=curve(capture,arm.id);
      return `<button data-arm="${arm.id}" aria-pressed="${arm.id===S.arm}"><span>${names[arm.id]}</span><i><b style="width:${100*v.hits/v.reviews}%"></b></i><b>${v.hits} / ${v.reviews}</b></button>`;
    }).join("")}</div>
    <div class="analysis"><h3>${names[S.arm]}</h3><p><strong>${pct(c.hits,c.reviews)}</strong> of reviewed pairs matched a receipt. That recovers <strong>${c.hits} of ${c.refs}</strong> known transactions in this controlled capture.</p>
    <p>Of ${c.generated} reference pairs proposed, ${c.represented} remained after the route policy. The review budget left ${c.represented-c.hits} of those unseen.</p></div>
  </div>
  <details><summary>Compare the four replication settings</summary>
    <p>The separate holdout is excluded from this table. Each setting has 384 reference transactions. Cells show exact matches at the current policy and budget.</p>
    <div class="scroll"><table><thead><tr><th>Method</th>${suite.map(s=>`<th>${s.routes} · ${s.id.endsWith("slow")?"slow":"fast"}</th>`).join("")}<th>All / ${c.reviews*4}</th></tr></thead><tbody>
    ${arms.map(a=>{
      const ns=suite.map(s=>curve(s,a.id).hits);
      return `<tr><th>${names[a.id]}</th>${ns.map(n=>`<td>${n}</td>`).join("")}<td><b>${ns.reduce((a,b)=>a+b,0)}</b></td></tr>`;
    }).join("")}</tbody></table></div>
  </details></section>`;
}
