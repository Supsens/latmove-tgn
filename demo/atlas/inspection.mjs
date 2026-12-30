function breakdown(events,p) {
  if(S.arm==="gap")return `<p>Shorter intervals rank first. This pair is separated by ${num(p.gapNs)} nanoseconds.</p>`;
  if(S.arm==="native")return `<p>The saved continuity tree assigned this pair ${asScore(p,S.arm)} using the original timestamps, account context and frozen event features. The model uses no completion receipt.</p>`;
  if(S.arm==="timing"){
    const between=events.filter(e=>e.outcome==="success"&&BigInt(e.time)>BigInt(events[p.a].time)&&BigInt(e.time)<BigInt(events[p.b].time)).length;
    return `<p>There were ${between} other successes between these records. The development lookup groups this count on a log scale and uses whether both principals agree. The resulting smoothed score is ${asScore(p,S.arm)}.</p>`;
  }
  const full=S.arm==="fitted", model=full?FULL:LOCAL;
  const values=featureExtractor(events)(p.a,p.b);
  if(full)values.unshift(p.scores.native);
  const {effects,score}=explain(model,values);
  const terms=["Native score","Same principal","Log elapsed time","Arrivals in gap","Departures in gap","Gap / typical interval","Prior relay share"].slice(full?0:1);
  const m=Math.max(...effects.map(Math.abs),.01);
  return `<p>The browser recomputed <b>${score.toFixed(6)}</b> using the frozen coefficients. Each bar shows a contribution to the log odds relative to the training mean. The output is a ranking score, not an incident probability.</p>
    <div class="weights">${terms.map((t,i)=>`<div><span>${t}</span><code>${+values[i].toFixed(4)}</code><i><b class="${effects[i]>=0?"right":"left"}" style="width:${Math.abs(effects[i])*50/m}%"></b></i><code>${effects[i]>=0?"+":""}${effects[i].toFixed(3)}</code></div>`).join("")}</div>
    <small>Intercept ${model.intercept.toFixed(3)} · Green increases the score and amber reduces it.</small>`;
}
function inspect(){
  const {p,block,own}=view(), a=block.events[p.a], b=block.events[p.b];
  const fields=[["Event ID","id"],["Time (ns)","time"],["Principal","principal"],["Protocol","auth"],["Outcome","outcome"]];
  if(!own) fields.push(["Transaction","tx"],["Request","request"],["Operation","operation"],["Step index","step"],["HTTP status","status"]);
  const reason=p.truth===null?"This local input has no receipt labels. A connected pair is a lead for review.":
    p.truth?"Both event IDs occur in order in one completed business transaction.":
    [a,b].every(e=>e.operation==="business")?"These calls belong to two distinct business transactions. The shared relay made the pair plausible.":
    [a,b].every(e=>e.operation==="single")?"The records describe two independent single calls. Their matching relay is coincidental.":
    "One record comes from a single call and the other from a business transaction. Their transaction IDs differ.";
  modal("Inspect records",`<div class="row"><h3 class="chain">${chain(route(block.events,p))}</h3>${status(p)}</div>
    <p>${reason}</p><table class="facts"><thead><tr><th>Field</th><th>First event</th><th>Second event</th></tr></thead><tbody>
    ${fields.map(([name,key])=>`<tr><th>${name}</th><td>${esc(a[key]??"Unknown")}</td><td>${esc(b[key]??"Unknown")}</td></tr>`).join("")}</tbody></table>
    <h3>Why this pair ranked here</h3>${breakdown(block.events,p)}
    <details><summary>Compare queue positions</summary><p>A dash means the route policy selected another pair. Values show rank before applying the review budget.</p>
    <table><thead><tr><th>Method</th><th>One per route</th><th>Repeats</th></tr></thead><tbody>${Object.keys(p.ranks).map(id=>`<tr><th>${names[id]}</th><td>${p.ranks[id][0]??"—"}</td><td>${p.ranks[id][1]}</td></tr>`).join("")}</tbody></table>
    <p>Candidate ID</p><code>${esc(p.id)}</code></details>`);
}
function sampleLog(){
  return ATLAS.captures[0].blocks[0].events.map(e=> JSON.stringify({
    event_id:e.id,block_id:0,timestamp_ns:e.time,source_host:e.from,destination_host:e.to,
    principal:e.principal,outcome:e.outcome,authentication_type:e.auth
  })).join("\n");
}
function importDialog(){
  modal("Score a log",`<p>Use an authorized, anonymized JSONL file. Each line represents one sign-in. The browser builds candidate paths and applies the six-feature local logistic model without sending records to a server.</p>
    <div class="file-box"><label for="upload">Choose a passive log</label><input type="file" accept=".jsonl,.ndjson,.txt" id="upload">
    <span>One block · 2–512 records · Up to 24 hours · 2 MiB maximum</span></div>
    <div class="row"><button data-act="sample" class="solid">Score example log</button>${btn("example","Download example",icon("export",18)+"Download example","link")}</div>
    <p id="feedback" role="status"></p>
    <details><summary>Input fields and limits</summary><pre>${esc(JSON.stringify(JSON.parse(sampleLog().split("\n")[0]),null,2))}</pre>
      <p>Use unique event IDs, one nonnegative numeric block ID and nanosecond timestamps as integer strings or integers. Use printable ASCII aliases of up to 128 characters. Principal may be null. Outcome is success or failure. Omit all transaction and receipt fields.</p></details>
    <p class="muted">The example contains all 128 passive records from the first holdout block, stripped of receipts. Both uploaded and example results are unverified. A new import replaces any previous local log.</p>`);
}
async function loadLog(file=null) {
  const dial=$("modal"), output=$("feedback");
  if(!output || !dial.open) return;
  output.textContent="Building paths and scoring candidates…";
  output.className="";
  const fields=[...dial.querySelectorAll('input,button[data-act="sample"]')];
  fields.forEach(t=>t.disabled=true);
  try {
    if(file && file.size>2*1024*1024) throw Error("Choose a file no larger than 2 MiB.");
    const block=await scoreBlock(parseLog(file?await file.text():sampleLog()),LOCAL);
    if(!dial.open||output!==$("feedback"))return;
    Object.assign(S,{own:{id:"own",label:"Local log",blocks:[block]},capture:"own",page:"paths",block:0,index:0,k:5,cap:1,arm:"local",misses:false});
    dial.close();
    navigate("paths");
    toast("Scored "+block.events.length+" records locally.");
  } catch(e) {
    output.className="error";
    output.textContent=e.message;
    if($("upload"))$("upload").value="";
  } finally {fields.forEach(t=>t.disabled=false);}
}
function transferTable(){
  const rows=EXTERNAL.filter(r=>r.k===S.k && r.cap===S.cap);
  return `<table><thead><tr><th>Ranker</th><th>Sample 0</th><th>Sample 12</th></tr></thead>
  <tbody>${ATLAS.arms.map(a=>`<tr><th>${names[a.id]}</th>${rows.filter(r=>r.arm===a.id).map(r=>`<td>${r.hits} / ${r.reviews}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function renderMethods(){
  return `<div class="heading"><h1>Methods</h1>${btn("import","Score a log",icon("upload",19)+"Score a log","solid")}</div>
  ${publicTable()}
  ${endpointPanel()}
  ${routePanel()}
  <section class="panel section prose"><h2>How the investigation works</h2>
  <p>The TGN uses past host interactions to score the next observed sign-in. A high score marks a surprising edge for review. The investigation compares the emitted chains with withheld, labeled AuthChain sequences. Green means a step appears in a predicted chain. The inspector lists the actual chain, including any extra events.</p>
  <p>The LANL lab runs a supervised temporal graph model trained with authentication and completed flow records. It uses the last four strictly earlier events at each endpoint. Sign-ins at the same second are scored before any of them enter the history. Imported records start with empty histories. The Event ranking tab uses an earlier sign-in model to compare fixed review counts.</p></section>
  <section class="panel section prose"><h2>How service pairs are verified</h2>
  <p>In the controlled service captures, a match requires two exact event IDs in the right order on a completed transaction receipt. The application recorded benign authenticated requests. A matching receipt verifies only that the calls belong to one transaction.</p>
  <div class="steps"><div><b>01 &nbsp; Propose</b><p>Link successful remote events through one relay, in strict time order, with three distinct hosts. Keep up to 32 predecessors per ending event.</p></div>
  <div><b>02 &nbsp; Rank</b><p>Sort by a passive score, breaking ties by candidate ID. The route policy can keep only the top occurrence of each ordered host triple in each block.</p></div>
  <div><b>03 &nbsp; Verify</b><p>Review the first <b>${S.k}</b> pairs per block. Only then compare the selected event IDs with the independent receipts. Each pair consumes one review.</p></div></div>
  <details><summary>Five ranking methods</summary>
    <dl><dt>Fitted ranker</dt><dd>Class-balanced logistic regression on seven standardized inputs. One is the native continuity score. The other six describe timing, account continuity and relay activity.</dd>
    <dt>Local logistic</dt><dd>A refit that removes the native score. The browser can run this model on a new block using only its passive observations.</dd>
    <dt>Timing lookup</dt><dd>A smoothed development match rate by same principal and the log-binned count of intervening successful events.</dd>
    <dt>Native continuity</dt><dd>A frozen tree using graph and history signals, with exact timestamp ordering and account context.</dd>
    <dt>Shortest gap</dt><dd>The shortest positive elapsed time between the two events ranks first.</dd></dl>
    <p>Both logistic models and the timing lookup use 22,669 proposals from two earlier development captures. The ablation and timing lookup are retrospective controls. The displayed score is specific to the method.</p>
  </details></section>
  <section id="transfer-panel" class="panel section prose"><div class="row"><h2>What changes on production calls?</h2><div class="controls">${select("cap","Route policy",[[1,"One per route"],[0,"Allow repeats"]],S.cap)}${stepper("budget","Budget",S.k,10)}</div></div>
  <p>These two Alibaba service trace samples have independently recorded parent calls, with no authentication or attack labels. Each sample has ten blocks. Change the same budget and route policy used in the explorer to compare exact parent links per review.</p>
  ${transferTable()}
  <p class="muted">At five reviews per block and one pair per route, both logistic models recover zero links on each sample. A shorter gap is much more informative here. This is a change of workload and reference, so the scores cannot be pooled with the authentication results.</p></section>
  <section class="panel section prose"><h2>Evidence and scope</h2>
  <p>The event ranking study evaluates a supervised temporal graph model, a history summary tree and a tree with a broader feature set. It uses an enriched chronological test partition from Los Alamos National Laboratory. The three methods see the same test events. Ties use a fixed hash of the event ID. The path explorer uses a separate controlled service study.</p>
  <p>The holdout and four replication settings contain 60 blocks with 7,680 recorded events and 1,920 known transactions. The path explorer embeds the union of each method’s top ten pairs under both policies and every reference pair. Only the highlighted three hosts and two arrows describe the selected records. Replay slows the sequence for inspection. Event times use UTC.</p>
  <details><summary>Source fingerprints and offline use</summary><p>SHA-256 values identify the inputs used to build this file. Export from this tab to save the curves, event summaries and fingerprints.</p>
  ${Object.entries(DIGESTS).map(([filename,digest])=>`<p><b>${esc(filename)}</b><br><code>${digest}</code></p>`).join("")}
  <p>The offline viewer keeps session state in memory. Exported files may contain the event aliases you import. The optional Windows workstation runs on loopback and stores reviewed cases in a separate journal.</p></details>
  ${location.pathname==="/research/atlas"?'<p><a href="/" class="link">Open analyst workstation</a></p>':""}</section>`;
}
