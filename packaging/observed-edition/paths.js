"use strict";
const $ = id => document.getElementById(id);
const study = JSON.parse($("evidence").textContent);
const names = {calibrated:"Fitted ranker", legacy:"Whole seconds", native:"Native timestamps", agreement:"Principal agreement", shortest_gap:"Shortest gap"};
function node(tag, value) {
  const el = document.createElement(tag);
  if (value !== undefined) el.textContent = value;
  return el;
}
function options(target, entries, selected) {
  target.replaceChildren(...entries.map(([value, label]) => new Option(label, value)));
  if (Array.from(target.options).some(o => o.value === selected)) target.value = selected;
}
function context() { return study[$("capture").value]; }
function selectedCases() {
  return context().cases.filter(r => r.arm === $("method").value && r.block_id === $("block").value);
}
function setupPairs() {
  const cases = selectedCases();
  options($("pair"), cases.map((r, i) => [r.first_event_id, (i+1)+" · "+r.source_host+" → "+r.relay_host]), $("pair").value);
  renderPair();
}
function renderPair() {
  const r = selectedCases().find(r => r.first_event_id === $("pair").value);
  const limit = Number($("budget").value);
  const counts = context().blocks.find(b => b.arm === r.arm && b.budget === String(limit) && b.block_id === r.block_id);
  $("blockSummary").textContent = "Block "+(Number(r.block_id)+1)+" · "+ counts.hits+" of "+counts.references+" verified pairs recovered in "+counts.reviews+" reviews.";
  $("route").textContent = [r.source_host,r.relay_host,r.destination_host].join(" → ");
  const reason = r.stage_at_five === "not_generated" ? "The candidate generator omitted this pair."
    : r.stage_at_five === "route_dedup" ? "Another pair represented this route."
    : Number(r.rank) > limit ? "Rank "+r.rank+" falls below the "+limit+"-review cutoff."
    : "Recovered at rank "+r.rank+" within the "+limit+"-review budget.";
  $("reason").textContent = reason + "  Elapsed "+(Number(r.gap_ns)/1e6).toLocaleString("en-US",{maximumFractionDigits:6})+" ms.";
  const event = (label, host, principal, id, ns) => {
    const section = node("div"); section.className = "event";
    section.append(node("h3", label+" · "+host));
    const fields = node("dl");
    for (const [k,v] of [["Principal",principal],["Event ID",id],["UTC epoch ns",ns]]) fields.append(node("dt",k),node("dd",v));
    section.append(fields); return section;
  };
  $("events").replaceChildren(event("First sign-in",r.relay_host,r.first_principal,r.first_event_id,r.first_ns),
    event("Second sign-in",r.destination_host,r.terminal_principal,r.terminal_event_id,r.terminal_ns));
}
function renderRouteCaps() {
  const visible = $("capture").value === "confirm" && $("budget").value === "5";
  $("routeCapPanel").hidden = !visible;
  if (!visible) return;
  const rows = [];
  for (const arm of ["calibrated", "native"]) {
    for (const [cap, label] of [["1","One"], ["2","Two"], ["5","Unlimited"]]) {
      const result = study.routeCaps[arm][cap];
      const tr = node("tr");
      for (const value of [names[arm], label, result.hits, result.distinct_routes_summed_across_blocks]) {
        tr.append(node("td", value));
      }
      rows.push(tr);
    }
  }
  $("routeCaps").replaceChildren(...rows);
}
function render() {
  renderRouteCaps();
  const d = context(), budget = $("budget").value;
  const selected = d.comparison.filter(r => r.budget === budget);
  $("overview").textContent = d.count+" receipt-linked pairs · "+d.events.toLocaleString("en-US")+" sign-ins · 12 blocks · "+d.duration.toFixed(3)+" s elapsed";
  $("plot").replaceChildren(); $("comparison").replaceChildren();
  const arms = Object.keys(names).filter(key => selected.some(r => r.arm === key));
  const method = $("method").value;
  options($("method"),arms.map(key => [key,names[key]]), arms.includes(method) ? method : (arms.includes("calibrated") ? "calibrated" : "native"));
  for (const arm of arms) {
    const r = selected.find(x => x.arm === arm);
    const row = node("div"); row.className = "barrow";
    const track = node("div"); track.className = "track";
    const fill = node("div"); fill.className = "fill"; fill.style.width = (100*r.hits/r.references)+"%";
    track.append(fill); row.append(node("span",names[arm]),track,node("strong",r.hits+" / "+r.references));
    $("plot").append(row);
    const tr = node("tr");
    for (const v of [names[arm], r.generated, r.represented, r.reviews, r.hits]) tr.append(node("td",v));
    $("comparison").append(tr);
  }
  const confirm = $("capture").value === "confirm";
  $("identity").hidden = !confirm;
  if (confirm) {
    const delegatedHits = arm => d.cases.filter(r=>r.arm===arm && r.first_principal!==r.terminal_principal
      && r.rank!=="" && Number(r.rank)<=Number(budget)).length;
    $("identity").textContent = "Among the 192 transactions that changed principal, the fitted ranker recovered "+delegatedHits("calibrated")+" and native timestamps recovered "+delegatedHits("native")+".";
  }
  $("ties").textContent = d.timing.reference_pairs_tied_seconds+" of "+d.count+" verified pairs fall within the same whole second. "+d.timing.reference_pairs_tied_native+" pairs share a native timestamp.";
  const blockIDs = [...new Set(d.blocks.map(r => r.block_id))];
  options($("block"),blockIDs.map(x=>[x,String(Number(x)+1)]),$("block").value);
  setupPairs();
}
$("capture").addEventListener("change",render);
$("budget").addEventListener("change",render);
$("method").addEventListener("change",setupPairs);
$("block").addEventListener("change",setupPairs);
$("pair").addEventListener("change",renderPair);
$("return").hidden = location.protocol === "file:";
render();

if (study.replication) {
  $("replicationPanel").hidden = false;
  for (const [routes, routeName] of [["primary","A"],["confirm","B"]]) {
    for (const [pace, speed] of [["primary","fast"],["slow","slow"]]) {
      const table = node("table");
      const caption = node("caption", "Route set "+routeName+" · "+speed);
      const head = table.createTHead().insertRow();
      for (const title of ["Policy","Verified pairs","Reviews","Exact hits","Routes reviewed"]) {
        head.append(node("th",title));
      }
      table.prepend(caption);
      const body = table.createTBody();
      for (const [arm,name] of [["native","Native timestamps"],["calibrated","Fitted ranker"],["all-occurrences","Fitted repeated-pair"]]) {
        const r = study.replication.find(item=>item.routes === routes && item.pace === pace && item.arm === arm);
        const row = body.insertRow();
        for (const value of [name,r.references,r.reviews,r.hits,r.routes_reviewed]) row.append(node("td",value));
      }
      const wrapper = node("div");
      wrapper.className = "scroll";
      wrapper.append(table);
      $("replicationCells").append(wrapper);
    }
  }
}

function externalTable(target, title, headers, rows) {
  const table = node("table");
  table.createCaption().textContent = title;
  const head = table.createTHead().insertRow();
  for (const label of headers) head.append(node("th", label));
  const body = table.createTBody();
  for (const cells of rows) {
    const row = body.insertRow();
    for (const value of cells) row.append(node("td", value));
  }
  const wrapper = node("div");
  wrapper.className = "scroll";
  wrapper.append(table);
  target.append(wrapper);
}

if (study.rpcTransfer) {
  const panel = $("rpcTransfer");
  panel.append(node("h3", "Alibaba production RPC"),
    node("p", "These service calls carry no authentication or attack labels. The publisher’s trace and hierarchical call IDs identify direct parents. The scorer saw neither ID. Each method reviewed five pairs per block, with one occurrence per route."));
  for (const [shard, methods] of Object.entries(study.rpcTransfer)) {
    const rows = ["native", "calibrated", "shortest_gap"].map(arm => {
      const r = methods[arm];
      return [names[arm], r.eligible, r.proposed, r.represented, r.reviewed, r.reviews];
    });
    externalTable(panel, "Trace shard " + shard, ["Method", "Eligible links", "Proposed links",
      "Retained links", "Exact hits", "Reviews"], rows);
  }
  panel.append(node("p", "Retained links count exact parent pairs that represented their route before the review cutoff."));
} else {
  $("rpcTransfer").append(node("p", "RPC transfer evidence is unavailable in this edition."));
}
if (study.windowsAudit) {
  const panel = $("windowsAudit");
  panel.append(node("h3", "OTRF Windows laboratory captures"),
    node("p", "A shared logon identifier corroborates a successful sign-in. The last column counts strictly ordered pairs across three named hosts within five minutes."));
  const rows = study.windowsAudit.map(r => [r.capture, r.event_4624, r.matched_4624_any_join,
    r.named_cross_host_network_logons, r.two_hop_candidates]);
  externalTable(panel, "Windows sign-in evidence", ["Recording", "Successful sign-ins", "Corroborated sign-ins",
    "Named cross-host sign-ins", "Eligible pairs"], rows);
}

if (study.lanl) {
  const l = study.lanl;
  $("lanl").textContent = l.unique_raw_logons_in_intervals.toLocaleString("en-US")+" source LogOn records across "+l.shift_intervals+" shift prefixes supplied an eligible predecessor for "+l.continuous_covered_terminals+" of "+l.tagged_terminals+" tagged terminals. The earlier sample supplied one for "+l.sampled_covered_terminals+". Eligibility establishes observable context; the causal link remains unknown.";
}

if (study.replay) {
  const replay = study.replay;
  const section = $("enterpriseReplay"), table = node("table"), head = node("tr");
  section.append(node("h3","Ranked tagged terminals"));
  section.append(node("p","A separate replay uses "+replay.windows+" tag-selected windows with cold model state, "+replay.events.toLocaleString("en-US")+" observations and "+replay.tagged_terminals+" publisher-tagged terminals. Each method generated "+replay.candidates.toLocaleString("en-US")+" candidate pairs. Counts below track distinct terminals at each stage. An exact enterprise path reference is unavailable."));
  for (const label of ["Method","Proposed","Route retained","Hits","Reviews"]) head.append(node("th",label));
  table.append(head);
  for (const key of ["native","calibrated"]) {
    const r = replay.arms[key], tr = node("tr");
    for (const value of [names[key],r.generated_tagged,r.represented_tagged,r.reviewed_tagged,r.reviews]) tr.append(node("td",value));
    table.append(tr);
  }
  const scroll = node("div"); scroll.className = "scroll"; scroll.append(table); section.append(scroll);
}

function readCsv(text) {
  const records = [];
  let record = [], value = "", quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (c === '"') {
      if (quoted && text[i+1] === '"') { value += '"'; i++; }
      else quoted = !quoted;
    } else if (!quoted && c === ",") { record.push(value); value = ""; }
    else if (!quoted && c === "\n") { record.push(value.replace(/\r$/, "")); records.push(record); record = []; value = ""; }
    else value += c;
  }
  if (quoted) throw Error("A quoted CSV field is incomplete.");
  if (record.length || value) { record.push(value.replace(/\r$/, "")); records.push(record); }
  return records;
}
const queueKeys = ["block_id","arm","rank","first_event_id","terminal_event_id"];
let queues = new Map(), queueFile, pageStart = 0;
function showQueue() {
  const rows = queues.get($("queueMethod").value).get($("queueBlock").value);
  const table = node("table"), head = node("tr");
  for (const label of ["Block ID","Method","Rank","First event ID","Terminal event ID"]) head.append(node("th",label));
  table.append(head);
  for (const row of rows.slice(pageStart,pageStart+20)) {
    const tr = node("tr");
    for (const value of row) tr.append(node("td",value));
    table.append(tr);
  }
  $("imported").replaceChildren(table);
  const end = Math.min(rows.length,pageStart+20);
  $("importStatus").textContent = queueFile.name+" · "+queueFile.total+" scored entries. Showing "+(pageStart+1)+"–"+end+" of "+rows.length+" for this method and block.";
  $("prevPage").disabled = pageStart === 0;
  $("nextPage").disabled = end === rows.length;
}
function chooseQueueBlock() {
  pageStart = 0;
  showQueue();
}
function chooseQueueMethod() {
  const blocks = [...queues.get($("queueMethod").value).keys()].sort((a,b)=>Number(a)-Number(b));
  options($("queueBlock"),blocks.map(id=>[id,id]),$("queueBlock").value);
  chooseQueueBlock();
}
$("queueMethod").addEventListener("change",chooseQueueMethod);
$("queueBlock").addEventListener("change",chooseQueueBlock);
$("prevPage").addEventListener("click",()=>{pageStart -= 20; showQueue();});
$("nextPage").addEventListener("click",()=>{pageStart += 20; showQueue();});
$("file").addEventListener("change", async () => {
  $("imported").replaceChildren(); $("importStatus").textContent = ""; $("queueControls").hidden = true;
  const file = $("file").files[0];
  if (!file) return;
  try {
    if (file.size > 16000000) throw Error("Choose a CSV of 16 MB or less.");
    const content = await file.text();
    if ($("file").files[0] !== file) return;
    const [headers,...rows] = readCsv(content.replace(/^\uFEFF/, ""));
    const indices = queueKeys.map(key=>headers?.indexOf(key) ?? -1);
    const invalid = "Choose a queue CSV produced by the local scorer.";
    if (indices.includes(-1) || new Set(headers).size !== headers.length) throw Error(invalid);
    queues = new Map();
    for (const record of rows) {
      const row = indices.map(i=>record[i]);
      const [block,arm,rank] = row;
      if (record.length !== headers.length || row.some(value=>!value.trim()) ||
          !Object.hasOwn(names,arm) || row[3] === row[4] ||
          [row[3],row[4]].some(id=>[...id].length>256) || !/^(0|[1-9]\d*)$/.test(block) || !/^[1-9]\d*$/.test(rank) || !Number.isSafeInteger(Number(rank))) throw Error(invalid);
      if (!queues.has(arm)) queues.set(arm,new Map());
      const blocks = queues.get(arm);
      if (!blocks.has(block)) blocks.set(block,[]);
      blocks.get(block).push(row);
    }
    for (const blocks of queues.values()) for (const group of blocks.values()) {
      const pairs = new Set(group.map(row=>JSON.stringify(row.slice(3))));
      if (pairs.size !== group.length) throw Error("Repeated event pair within one method and block.");
      group.sort((a,b)=>Number(a[2])-Number(b[2]));
      if (group.some((r,i)=>i>0 && r[2]===group[i-1][2])) throw Error("Duplicate rank within one method and block.");
    }
    if (!rows.length) { $("importStatus").textContent = file.name+" contains zero scored entries."; return; }
    queueFile = {name:file.name,total:rows.length};
    options($("queueMethod"),[...queues.keys()].map(arm=>[arm,Object.hasOwn(names,arm)?names[arm]:arm]),"calibrated");
    $("queueBlock").replaceChildren();
    chooseQueueMethod();
    $("queueControls").hidden = false;
  } catch(error) { if ($("file").files[0] === file) $("importStatus").textContent = error.message; }
});
