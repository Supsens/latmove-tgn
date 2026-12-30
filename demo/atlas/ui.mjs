const $ = id => document.getElementById(id);
const esc = value => String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = n => n.toLocaleString("en-US");
const pad = n => String(n).padStart(2,"0");
const pct = (a,b) => (100*a/b).toFixed(1)+"%";
const ms = n => n>0&&n<1000 ? n+" ns" : (n/1e6).toLocaleString("en-US",{maximumFractionDigits:3})+" ms";
const tod = e => new Date(Number(BigInt(e.time)/1000000n)).toISOString().slice(11,23);
const clipped = (s,n=12) => s.length>n ? s.slice(0,n)+"…" : s;
const asScore = (p,arm) => arm==="gap" ? ms(p.gapNs) : p.scores[arm].toFixed(4);
const names = {fitted:"Fitted ranker",local:"Local logistic",timing:"Timing lookup",native:"Native continuity",gap:"Shortest gap"};
const models = {graph:"Temporal graph",history:"History tree",broad:"Broader tree"};
const pages = {investigation:["Investigation","search"],queue:["Path review","relay"],lab:["LANL lab","lab"],events:["Event ranking","bars"],paths:["Service links","graph"],methods:["Methods","layers"]};
Object.assign(paths,{
  relay:'<path d="M9 6h9a4 4 0 0 1 0 8H6a3 3 0 1 0 0 6h9m-2-3 3 3-3 3"/><circle cx="6" cy="6" r="3"/>',
  lab:'<path d="M8 3h8m-6 0v7L4 20q0 1 1 1h14q1 0 1-1L14 10V3M7 15h10"/>',
  graph:'<path d="M10 6 5.5 15M14 6l4.5 9M7 18h10"/><circle cx="12" cy="4.5" r="2.6"/><circle cx="4.5" cy="18" r="2.6"/><circle cx="19.5" cy="18" r="2.6"/>',
  bars:'<path d="M4 20v-7m8 7V4m8 16V9"/>',
  play:'<path d="M6 3.5v17L20 12z"/>',
  pause:'<path d="M8 4v16m8-16v16"/>',
  tour:'<circle cx="12" cy="12" r="10"/><path d="m10 8 6 4-6 4z"/>',
  replay:'<path d="M3 4v5h5M3.7 8.1A9 9 0 1 1 3 14"/>',
  copy:'<rect x="8" y="7" width="13" height="14" rx="2"/><path d="M15 7V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',
  verified:'<circle cx="12" cy="12" r="10"/><path d="m7 12 3.5 3.5L17 9"/>',
  miss:'<circle cx="12" cy="12" r="10"/><path d="M7 12h10"/>',
  unknown:'<circle cx="12" cy="12" r="10"/><path d="M9 9a3 3 0 1 1 5 2.5q-2 1-2 2.5m0 3v.1"/>',
  minus:'<path d="M5 12h14"/>', ne:'<path d="M5 19 19 5H6m13 0v13"/>',
  upload:'<path d="M12 17V3m-5 5 5-5 5 5M3 16v4h18v-4"/>'
});
const selected = (a,b)=>a===b?" selected":"";
const btn=(action,title,content,cls="",other="")=>`<button type="button" class="${cls}" data-act="${action}" aria-label="${esc(title)}" ${other}>${content}</button>`;
const select=(id,label,values,current)=>`<div class="pick"><select aria-label="${esc(label)}" id="${id}">${values.map(([k,v])=>`<option value="${esc(k)}"${selected(k,current)}>${esc(v)}</option>`).join("")}</select>${icon("down",17)}</div>`;
const stepper=(id,title,n,max)=>`<div class="step"><span>${title}</span><div>${btn(id+"-down","Decrease "+title.toLowerCase(),icon("minus",18),"",n<=1?"disabled":"")}<output id="${id}-value">${n}</output>${btn(id+"-up","Increase "+title.toLowerCase(),icon("plus",18),"",n>=max?"disabled":"")}</div></div>`;
const status = p=>p.truth===null ? `<span class="state neutral">${icon("unknown",20)}Unverified</span>` : p.truth ? `<span class="state good">${icon("verified",20)}Matched</span>` : `<span class="state bad">${icon("miss",20)}Unmatched</span>`;
const chain=arr=>arr.map(n=>`<span title="${esc(n)}">${esc(n)}</span>`).join(icon("arrow",17));
let EXPORTED,INTAKE,DISPOSITION,STATIC,STATIC_MODELS,EXPOSURE,WITHHELD,TYPES,SUPPORT,FUTURES,REPEATS,MEANS,PAIRED,COVER,DECODE,LOGS,AGES,WRITE,ATLAS,LANL,FULL,LOCAL,EXTERNAL,DIGESTS,JOINT,FAMILIES,CONTEXT,AUDIT,PUBLIC,COVERAGE,STREAM,ROUTE;
const S={page:"investigation",capture:"holdout",block:0,arm:"fitted",cap:1,k:5,index:0,budget:246,compare:"history",tag:0,own:null,misses:false,tour:-1};
function head() {
  $("top").innerHTML=`<a href="#investigation" class="brand">${brandMark}<b>Tracepoint</b> <span>Atlas</span></a>
  <nav aria-label="Workspace">${Object.entries(pages).map(([id,[text,key]])=>`<a href="#${id}" ${S.page===id?'aria-current="page"':""}>${icon(key,21)}${text}</a>`).join("")}</nav>
  <div class="actions">${btn("tour","Walkthrough",icon("tour",21)+"<span>Walkthrough</span>","quiet")}${btn("export","Export",icon("export",19)+"Export","solid")}</div>`;
}
let noticeTimeout;
function toast(msg) {
  $("toast").textContent=msg;
  $("toast").hidden=false;
  clearTimeout(noticeTimeout);
  noticeTimeout=setTimeout(()=>$("toast").hidden=true,3000);
}
function modal(title,content) {
  const dial=$("modal");
  dial.innerHTML=`<div class="modal-top"><h2 id="modal-title">${title}</h2>${btn("close","Close",icon("close",24),"quiet")}</div><div class="inside">${content}</div>`;
  if(!dial.open) dial.showModal();
  dial.scrollTop=0;
}
function download(name,data,type="application/json") {
  const text=typeof data==="string"?data:JSON.stringify(data,null,2);
  const link=document.createElement("a");
  link.href=URL.createObjectURL(new Blob([text],{type}));
  link.download=name;
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),2000);
}
function exportResult() {
  const metadata={app:"Tracepoint Atlas",page:S.page,version:1};
  if(S.page==="investigation"){
    const {cell,reference,links,exact}=investigation();
    download("tracepoint-"+reference.id+".json",{...metadata,source:"AuthChain simulation",selection:I,reference,links,exact,comparison:compareData(reference),threshold:cell.threshold,semantics:cell.semantics,originalGateMetrics:cell.metrics});
  } else if(S.page==="queue"){
    exportLinks(metadata);
  } else if(S.page==="lab"){
    const {e,c,events,values,local}=currentRun();
    download("tracepoint-event-"+c.id+".json",{...metadata,source:local?"Local":"Enriched LANL",...(!local?{recencyTest:{...H,...historyProbe()}}:{}),weights:JOINT.sha,cutoff:JOINT.threshold,event:e,tagged:c.tagged,mask:L.mask,scores:values,...(local?{localInvestigation:localSelection()}:{}),history:c.history.map(side=>side.map(h=>events[h.id]))});
  } else if(S.page==="paths"){
    const {capture,block,queue}=view();
    const rows=queue.map(p=>({rank:p.ranks[S.arm][ATLAS.caps.indexOf(S.cap)],id:p.id,
      first:block.events[p.a],second:block.events[p.b],gapNs:p.gapNs,score:p.scores[S.arm],matched:p.truth}));
    download("tracepoint-"+S.capture+"-"+block.id+".json",{...metadata,source:S.capture==="own"?"Unverified local input":"Controlled authenticated service capture",capture:capture.id,block:block.id,method:S.arm,onePerRoute:!!S.cap,budget:S.k,rows});
  } else if(S.page==="events"){
    download("tracepoint-events-"+S.budget+".json",{...metadata,source:"Enriched LANL test partition",events:LANL.events,positives:LANL.positives,models:LANL.models,point:LANL.points[S.budget-1],tags:LANL.tags,sourceControl:LANL.sourceControl,restoration:{selection:R,evidence:STREAM}});
  } else {
    download("tracepoint-evidence.json",{...metadata,digests:DIGESTS,transfer:EXTERNAL,publicDatasets:PUBLIC,expandedScopes:EXPORTED,admission:INTAKE,captureFiles:DISPOSITION,flowExposure:COVERAGE,restoration:STREAM,route:ROUTE,rankers:ATLAS.arms,curves:ATLAS.captures.map(c=>({capture:c.id,curves:c.curves})),events:LANL});
  }
  toast("Export prepared for download.");
}
