const guide = [
  ["investigation","From five steps to two","This simulated DCOM sequence was absent from training. Three alerts fired. Only steps 3 and 4 formed a path. Select Inspect path to see the actual prediction.",{}],
  ["investigation","Recover a complete sequence","A second simulation shows why the linking rule matters. Reviewing five same-principal paths recovers all five steps here. The simulator gives each attack a consistent account, so this case is unusually favorable.",{}],
  ["queue","Search beyond alerts","This single simulation mixes all four families. The browser builds the queue from every sign-in. Candidate four is a complete two-step path with just one alert. Choose Linkage only to see what the neural scores add.",{}],
  ["lab","Check what drives an alert","This tagged LANL sign-in is scored in your browser. Choose Hide source history to see how much the earlier activity matters.",{}],
  ["lab","Examine the network flow","This sign-in has completed traffic in the preceding 30 minutes. Compare its score with and without flow features. This row comes from the enriched test partition.",{}],
  ["methods","Check transfer","The same frozen models see other public datasets with different types of labels. Compare them within each row. A missing flow feed is represented by zero inputs.",{}],
  ["paths","A verified transaction","Both sign-ins belong to the same completed transaction. Play the sequence, then inspect the two event IDs and the receipt.",{index:0}],
  ["paths","A plausible mistake","The second-ranked path also has a connecting relay. Its two requests have different transaction IDs, so the pair fails the receipt check.",{index:1}],
  ["paths","Where did the others go?","The five-review queue leaves known transactions unseen. Some lose to another pair on the same route. A dash in the rank column marks those cases.",{misses:true,index:0}],
  ["events","Compare equal workloads","At 100 reviews the graph retrieves 34 tags and the history tree retrieves 25. Watch what happens when both get a larger budget.",{budget:100}],
  ["events","The order reverses","At 500 reviews the history tree finds 40 tags and the graph finds 36. Only ten tags even have a possible incoming link in the audited prefixes.",{budget:500}],
  ["methods","Test a different workload","Scroll to the production call comparison. The shortest gap wins here, while both logistic models find zero parent links at the original budget.",{}]
];
function tour(n){
  if(n<0 || n>=guide.length){S.tour=-1;$("guide").hidden=true;return;}
  const [page,title,text,settings]=guide[n];
  Object.assign(S,{capture:"holdout",block:0,k:5,cap:1,arm:"fitted",misses:false,index:0,compare:"history",tour:n},settings);
  if(page==="investigation")Object.assign(I,n===0?{fixture:"v2",family:"DCOM",method:"tgn",seed:42,ref:"dcom-p0005",step:2,mode:"gate"}:{fixture:"v1",family:"PassTheHash",method:"tgn",seed:42,ref:"passthehash-p0024",step:1,mode:"context"});
  if(page==="queue")FP.open=false;
  if(page==="queue")Object.assign(Q,{future:null,fixture:"v2",seed:42,scope:"all",cost:"20",method:"linkage_tgn",pick:3,blind:false});
  if(page==="lab")Object.assign(L,{index:0,source:n===3?"tags":"flow",mask:""});
  navigate(page);
  $("guide").hidden=false;
  $("guide").innerHTML=`<div><small>Walkthrough · ${n+1} / ${guide.length}</small><b>${title}</b><p>${text}</p></div><div class="controls">
    ${n?btn("tour-prev","Previous step",icon("back"),"outline"):""}
    ${btn("tour-next","Next step",n===guide.length-1?"Finish":"Next "+icon("arrow"),"solid")}
    ${btn("tour-close","End walkthrough",icon("close",20),"quiet")}</div>`;
  if(n===0)tracePlay(true);
  if(n===6)replay(true);
  if(n===guide.length-1)$("guide").scrollIntoView({block:"start"});
}
function navigate(page){
  S.page=page;
  if(location.hash!=="#"+page)history.replaceState(null,"","#"+page);
  render(); window.scrollTo(0,0);
}
function render(focus=null) {
  $("toast").hidden=true;
  stopAnimation();
  head();
  document.title=pages[S.page][0]+" · Tracepoint Atlas";
  $("main").innerHTML=({investigation:renderInvestigation,queue:renderQueue,lab:labContent,paths:renderPaths,events:renderEvents,methods:renderMethods})[S.page]();
  if(S.page==="queue")qFocus();
  if(focus)document.querySelector(focus)?.focus({preventScroll:true});
}
function choose(arm) {
  S.arm=arm; S.index=0; S.misses=false;render("#arm");
}
document.addEventListener("keydown",e=>{
  if(!e.target.dataset?.draw)return;
  const next={ArrowLeft:FP.draw-1,ArrowRight:FP.draw+1,Home:1,End:50}[e.key];
  if(typeof next==="number"){e.preventDefault();futureTicket++;markFuture(next,true);}
});
document.addEventListener("change",e=>{
  const {id,value}=e.target;
  if(id==="cmp-model"){
    comparisonModel=value;
    $("input-comparison").outerHTML=comparePanel();
    $("cmp-model").focus({preventScroll:true});return;
  }
  if(id.startsWith("age-")){changeAge(id,value);return;}
  if(id.startsWith("fp-")){changeFuture(id,value);return;}
  if(id.startsWith("q-")){qSelect(id,value);return;}
  if(["fixture","method","seed","family","ref","mode"].includes(id)){
    I[id]=id==="seed"?Number(value):value;
    if(I.method!=="tgn"&&I.mode==="peak")I.mode="context";
    if(id==="fixture"||id==="family"){I.ref="";I.step=0;}
    if(id==="ref")I.step=0;
    render("#"+id);
    if(id==="mode")window.scrollTo(0,0);
  }
  if(id==="source"||id==="event"){
    if(id==="source")L.source=value;
    L.index=id==="event"?Number(value):0;
    L.mask="";
    render("#"+id);
  }
  if(id==="local-gate"||id==="local-pick"){
    if(id==="local-gate"){L.gate=value==="true";L.lead=0;}else L.lead=+value;
    $("local-leads").outerHTML=localLeads();$(id).focus({preventScroll:true});
  }
  if(id==="route-window"){routeWidth=+value;$("route-result").innerHTML=routeResult();}
  if(id==="stream-seed"||id==="stream-id"||id==="stream-period")changeRestoration(id,value);
  if(id==="feed-day")setFeedDay(+value);
  if(id==="archive-id"){archiveCase(value);$("archive-id").focus();}
  if(id==="endpoint-scope"||id==="endpoint-seed"){
    if(id==="endpoint-scope")resolver.scope=value;else resolver.seed=+value;
    $("endpoint-panel").innerHTML=endpointResult();
  }
  if(id==="public-model"){L.sort=value;render("#public-model");}
  if(id==="mask"){L.mask=value;render("#mask");}
  if(id==="graph-file"&&e.target.files.length){
    const file=e.target.files[0];
    $("graph-log").value="";
    $("input-error").textContent="";
    if(file.size>2097152){$("input-error").textContent="Choose a file no larger than 2 MiB.";return;}
    const target=$("graph-log");
    file.text().then(s=>target.value=s).catch(()=>{if($("input-error"))$("input-error").textContent="This file could not be read.";});
  }
  if(id==="capture"){
    if(value==="import"){e.target.value=S.capture;importDialog();return;}
    Object.assign(S,{capture:value,block:0,index:0,misses:false});
    if(value==="own")S.arm="local";
    render("#capture");
  }
  if(id==="cap"){S.cap=Number(value);S.index=0;render("#cap");}
  if(id==="arm")choose(value);
  if(id==="compare"){S.compare=value;updateBudget(S.budget);}
  if(id==="upload" && e.target.files.length)loadLog(e.target.files[0]);
});
document.addEventListener("input",e=>{
  if(e.target.id==="trace-seek"){stopAnimation();traceSeek(+e.target.value);}
  if(e.target.id==="seek"){stopAnimation();seek(Number(e.target.value)/1000);}
  if(e.target.id==="budget")updateBudget(Number(e.target.value));
});
document.addEventListener("click",async e=>{
  const el=e.target.closest("button"), chart=e.target.closest("#chart");
  if(el?.dataset.localId){
    L.index=L.local.cases.findIndex(c=>c.id===el.dataset.localId);L.mask="";
    render("#event");window.scrollTo(0,0);return;
  }
  if(chart) {
    const svgPoint=new DOMPoint(e.clientX,e.clientY).matrixTransform(chart.getScreenCTM().inverse());
    updateBudget((svgPoint.x-66)/1.4);
  }
  if(!el)return;
  if(S.page==="queue"&&queueClick(el))return;
  if(el.hasAttribute("data-step")){
    I.step=Number(el.dataset.step);
    document.querySelectorAll("[data-step]").forEach(t=>t.setAttribute("aria-pressed",t===el));
    $("step-detail").innerHTML=stepDetail();
    return;
  }
  const {act,row,arm,tag}=el.dataset;
  if(row!==undefined){
    S.index=Number(row);render('[data-row="'+row+'"]');
    if($("selection").getBoundingClientRect().top < -50)$("selection").scrollIntoView({block:"start"});
    return;
  }
  if(tag!==undefined){
    S.tag=Number(tag);
    $("tiles").innerHTML=tagMap();
    document.querySelector('[data-tag="'+tag+'"]').focus({preventScroll:true});
    return;
  }
  if(arm){choose(arm);$("selection").scrollIntoView();return;}
  switch(act){
    case "to-stream":$("toast").hidden=true;e.preventDefault();$("stream").scrollIntoView({block:"start"});$("stream-seed").focus({preventScroll:true});break;
    case "trace-replay":case "trace-play":tracePlay(act==="trace-replay");break;
    case "inspect-path":inspectPath();break;
    case "lab-prev":case "lab-next":L.index+=act==="lab-next"?1:-1;L.mask="";render('[data-act="'+act+'"]');break;
    case "archive":archiveCase();break;
    case "graph-input":inputLab();break;
    case "run-model":runLocal();break;
    case "age-detail":{
      const current=currentRun();
      if(current.c.tagged)H.id=current.c.id;
      $("history-probe").outerHTML=hRender();
      $("history-probe").scrollIntoView({block:"start"});
      $("age-case").focus({preventScroll:true});break;
    }
    case "mixed":FP.open=false;Object.assign(Q,{future:null,fixture:I.fixture,seed:I.seed,pick:0,method:"linkage_tgn",scope:"all",cost:"20",blind:false});navigate("queue");break;
    case "local-queue":FP.open=false;Object.assign(Q,{future:null,fixture:"local",method:"linkage",pick:0,scope:"all",cost:"20",blind:false});navigate("queue");break;
    case "drop-local":clearQueueInput();Object.assign(L,{source:"all",index:0,local:null,mask:""});render();toast("Local records cleared.");break;
    case "tour":tour(0);break;
    case "tour-close":tour(-1);break;
    case "tour-prev":tour(S.tour-1);break;
    case "tour-next":tour(S.tour+1);break;
    case "close":$("modal").close();break;
    case "inspect":inspect();break;
    case "export":exportResult();break;
    case "import":importDialog();break;
    case "example":download("tracepoint-example.jsonl",sampleLog()+"\n","application/x-ndjson");break;
    case "sample":loadLog();break;
    case "remove":Object.assign(S,{capture:"holdout",block:0,arm:"fitted",own:null,index:0,misses:false});render();toast("Local log cleared.");break;
    case "play":case "replay":replay(act==="replay");break;
    case "copy":{
      const {p,block}=view();
      try{await navigator.clipboard.writeText(block.events[p.a].tx);toast("Transaction ID copied.");}
      catch{const range=document.createRange();range.selectNodeContents(document.querySelector(".receipt code"));const sel=getSelection();sel.removeAllRanges();sel.addRange(range);toast("ID selected. Use your device’s Copy command.");}
      break;
    }
    case "next":case "prev": S.block+=act==="next"?1:-1;S.index=0;S.misses=false;render('[data-act="'+act+'"]');break;
    case "budget-up":case "budget-down": S.k+=act==="budget-up"?1:-1;S.index=0;render('[data-act="'+act+'"]');break;
    case "reviews-up":case "reviews-down":updateBudget(S.budget+(act==="reviews-up"?1:-1));break;
    case "misses": S.misses=!S.misses;S.index=0;render();$("selection").scrollIntoView();break;
  }
});
$("modal").addEventListener("click",e=>{if(e.target===$("modal"))$("modal").close();});
function fromHash(){
  const page=location.hash.slice(1);
  S.page=Object.hasOwn(pages,page)?page:"investigation";
  tour(-1);render();window.scrollTo(0,0);
}
async function start() {
  const payload=Uint8Array.from(atob($("payload").textContent),c=>c.charCodeAt(0));
  const stream=new Blob([payload]).stream().pipeThrough(new DecompressionStream("gzip"));
  ({EXPORTED,INTAKE,DISPOSITION,STATIC,STATIC_MODELS,EXPOSURE,WITHHELD,TYPES,SUPPORT,FUTURES,REPEATS,MEANS,PAIRED,COVER,DECODE,LOGS,AGES,WRITE,ATLAS,LANL,FULL,LOCAL,EXTERNAL,DIGESTS,FAMILIES,JOINT,CONTEXT,AUDIT,PUBLIC,COVERAGE,STREAM,ROUTE}=await new Response(stream).json());
  await prepareQueues();
  document.addEventListener("toggle",e=>{
    if(e.target.id==="q-compare"&&e.target.open&&$("q-matrix"))$("q-matrix").innerHTML=qComparison(reviewState());
  },true);
  window.addEventListener("hashchange",fromHash);
  fromHash();
}
start().catch(e=>{
  $("main").textContent="Could not load the offline evidence. Open a fresh copy in a current browser. "+e.message;
  console.error(e);
});
