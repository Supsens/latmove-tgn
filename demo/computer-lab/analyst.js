"use strict";
const $=id=>document.getElementById(id);
const elt=(tag,text,cls)=>{const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e;};
const names={open:"Open",in_review:"In review",benign:"Closed as benign",escalated:"Escalated"};
const numeric=x=>Number(x).toLocaleString("en-US",{maximumFractionDigits:12,useGrouping:false});
const stateBadge=s=>elt("span",names[s]||s,"badge "+s);
let items=[], current=null, requestIndex=0, saving=false;
function archiveTime(s) {
  const day=Math.floor(s/86400), v=s-day*86400;
  return "D+"+day+" "+[Math.floor(v/3600),Math.floor(v/60)%60,v%60].map(x=>String(x).padStart(2,"0")).join(":");
}
function term(list,key,value){
  const group=elt("div");group.append(elt("dt",key),elt("dd",value));list.append(group);
}
function controls(lock){saving=lock;["disposition","case-note","save-review","case-filter"].forEach(id=>$(id).disabled=lock);for(const b of $("cases").querySelectorAll("button"))b.disabled=lock;}
function queue(){
  const filter=$("case-filter").value;
  const filtered=items.filter(c=>!filter||c.status===filter);
  $("queue-summary").textContent=filtered.length+" of "+items.length+" verified alerts · highest score first";
  $("cases").replaceChildren();
  for(const c of filtered){
    const b=elt("button",null,"case-row");b.type="button";b.dataset.id=c.id;
    b.setAttribute("aria-pressed",String(current?.id===c.id));
    b.append(elt("strong",c.source+" → "+c.destination),stateBadge(c.status),elt("small",archiveTime(c.timestamp)+" · #"+c.id));
    b.onclick=()=>choose(c.id,true);$("cases").append(b);
  }
  if(!filtered.length)$("cases").append(elt("p","No cases match this status.","empty-list"));
}
function clear(message){current=null;$("case-body").hidden=true;$("case-state").replaceChildren();$("empty").hidden=false;$("empty").textContent=message;}
function display(payload,preserveNote=false) {
  const c=payload.case,p=payload.provenance;
  current=c; $("case-body").hidden=false;$("empty").hidden=true;$("case-state").replaceChildren(stateBadge(c.status));
  $("source").textContent=c.source;$("dest").textContent=c.destination;
  const facts=$("case-facts");facts.replaceChildren();
  const op=c.threshold_semantics==="strict"?">":"≥";
  [["Event ID","#"+c.event_id],["Dataset-relative time",archiveTime(c.timestamp)],
    ["TGN score",numeric(c.score)],["Frozen threshold",op+" "+numeric(c.threshold)]].forEach(([k,v])=>term(facts,k,v));
  $("case-proof").textContent="Run "+p.run_id+" · seed "+p.seed+" · "+p.alert_count+" threshold crossings across "+
    Number(p.test_event_count).toLocaleString("en-US")+" scored events. Scores are not attack probabilities. Time is elapsed since the archive origin.";
  const feats=$("features");feats.replaceChildren();
  for(const [k,v] of Object.entries(c.features||{}))term(feats,k.replace(/^feature_/,"").replaceAll("_"," "),numeric(v));
  if(!preserveNote){$("case-note").value="";$("disposition").value="";$("save-status").textContent="";}
  const h=$("history");h.replaceChildren();
  if(!payload.timeline.length) h.append(elt("p","No reviews yet. The original model decision is preserved."));
  else {
    const list=elt("ol");
    for(const entry of payload.timeline){
      const li=elt("li");
      const t=elt("time",entry.timestamp);li.append(elt("strong",names[entry.status]||entry.status),t,elt("p",entry.note));list.append(li);
    }
    h.append(list);
  }
  queue();
}
async function choose(id,navigate=false) {
  if(saving)return;
  if(current?.id===id)return;
  if($("case-note").value.trim() && !confirm("Discard the unsaved review note?"))return;
  const key=++requestIndex;
  controls(true);
  $("case-body").setAttribute("aria-busy","true");
  try {
    const res=await fetch("/api/cases/"+encodeURIComponent(id),{cache:"no-store"});
    if(!res.ok)throw Error();
    const data=await res.json();if(key!==requestIndex)return;display(data);
    if(navigate && matchMedia("(max-width:800px)").matches)$("case-title").scrollIntoView({block:"start"});
  } catch{if(key===requestIndex){clear("Case evidence unavailable. Reload to check the local archive.");queue();}}
  finally{if(key===requestIndex){controls(false);$("case-body").removeAttribute("aria-busy");}}
}
async function init(){
  try{
    const res=await fetch("/api/cases",{cache:"no-store"});if(!res.ok)throw Error();
    const data=await res.json();items=data.cases.sort((a,b)=>b.score-a.score||a.timestamp-b.timestamp||String(a.id).localeCompare(String(b.id)));
    queue(); if(items.length)await choose(items[0].id);else clear("This run has no threshold crossings.");
  }catch{clear("The local case archive could not be verified. No sample alerts were substituted.");$("queue-summary").textContent="Evidence unavailable.";}
}
$("case-filter").onchange=()=>{
  queue();
  const first=items.find(r=>!$("case-filter").value||r.status===$("case-filter").value);
  if(first && (!current||($("case-filter").value&&current.status!==$("case-filter").value)))void choose(first.id);
  else if(!first && !$("case-note").value.trim())clear("No cases in this status.");
};
$("case-form").onsubmit=async event=>{
  event.preventDefault();if(!current||saving)return;
  const note=$("case-note").value.trim(),status=$("disposition").value,id=current.id;
  if(!note||!status){$("save-status").textContent="Choose a disposition and enter a note.";return;}
  controls(true);$("save-status").textContent="Saving local review…";
  try{
    const res=await fetch("/api/cases/"+encodeURIComponent(id)+"/review",{method:"POST",
      headers:{"Content-Type":"application/json"},body:JSON.stringify({status,note,expected_revision:current.revision})});
    if(res.status===409){
      const live=await fetch("/api/cases/"+encodeURIComponent(id),{cache:"no-store"});
      if(live.ok)display(await live.json(),true);
      $("save-status").textContent="A newer review exists. Read its history before saving your note again.";return;
    }
    if(!res.ok)throw Error();
    const data=await res.json();items=items.map(c=>c.id===id?{...c,status:data.case.status,revision:data.case.revision}:c);
    display(data);$("save-status").textContent="Saved in the local review journal.";
  }catch{$("save-status").textContent="Not saved. Your note is still here; check the launcher and try again.";}
  finally{controls(false);}
};
void init();
