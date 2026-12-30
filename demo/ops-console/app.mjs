import {api,enc,href,intakeNotice,reviewPayload,route} from './model.mjs';
import {shell,view,busy,errorView,tableResults,reviewForm,eventForm,readinessPanel} from './views.mjs';
import {topology} from './topology.mjs';
import {decodeLog,fileLimit,importForm,preview,receiptCounts} from './log-import.mjs';

import {guidedCases, chronology} from './investigation.mjs';

const root = document.querySelector('#app'), modal = document.querySelector('#dialog'), toast = document.querySelector('#notice');
const state = {page:'overview',id:'',workspace:null,detail:null,query:'',status:'all',pageNumber:1,mapFilter:'all',node:'',request:0};
let readRequest, toastTimer, returnFocus, submitPending=false, eventId, previousHash;
const reviewDrafts=new Map();
let importSelection=null, importPreviewId=0, importChanged=false;
const sourceScope=()=>new URL(location.href).searchParams.get('origin') || '';
const queryScope=source=>source?'?origin='+enc(source):'';
function setScope(source,replace=false) {
  const url=new URL(location.href);
  if(source)url.searchParams.set('origin',source);else url.searchParams.delete('origin');
  history[replace?'replaceState':'pushState'](null,'',url);
}
function message(text) {
  clearTimeout(toastTimer); toast.textContent=text; toast.hidden=false;
  toastTimer=setTimeout(()=>{toast.hidden=true;},6000);
}
function showModal(contents) {
  returnFocus=document.activeElement;
  modal.innerHTML=contents; modal.showModal();
  modal.querySelector('[data-initial-focus]')?.focus();
}
function closeModal() { if (!submitPending) modal.close(); }
modal.addEventListener('cancel',event=>{if(submitPending)event.preventDefault();});
modal.addEventListener('close',()=>{if(returnFocus?.isConnected)returnFocus.focus();});
modal.addEventListener('close',()=>{
  importSelection=null;++importPreviewId;
  if(importChanged){importChanged=false;navigate({refresh:true});}
});
async function showLogPreview(file,example=false) {
  const form=modal.querySelector('#import-form');
  if(!form||submitPending)return;
  const token=++importPreviewId, target=form.querySelector('#import-preview'), alert=form.querySelector('[role=alert]'), submit=form.querySelector('[type=submit]');
  if(example)form.querySelector('#log-file').value='';
  importSelection=null;submit.disabled=true;alert.textContent='';target.textContent='Reading…';
  try{
    if(!example && (!file || file.size>fileLimit))throw Error('Choose a JSONL or Windows XML file of 1 MiB or less.');
    const sample=example?await fetch('/api/ops/example-log',{cache:'no-store'}):null;
    if(sample&&!sample.ok)throw Error('The included example could not be read.');
    let parsed, windows;
    if(!example && /\.xml$/i.test(file.name)){
      const response=await fetch('/api/ops/windows-preview',{method:'POST',headers:{'Content-Type':'application/xml'},body:file});
      const payload=await response.json();
      if(!response.ok)throw Error(typeof payload.detail==='string'?payload.detail:'Could not preview the Windows export.');
      windows=payload.skipped;
      parsed=decodeLog(payload.events.map(r=>JSON.stringify(r)).join('\n'));
    }else parsed=decodeLog(sample?await sample.text():await file.text());
    if(token!==importPreviewId||!form.isConnected||!modal.open)return;
    importSelection=parsed;
    target.innerHTML=preview(example?'Included example · sanitized recorded fixture':file.name,parsed);
    if(windows){const note=document.createElement('p');note.textContent='Windows Security · pseudonymized locally. Skipped: '+windows.unsupported+' other event types, '+windows.incomplete+' incomplete logons. Nothing has been added to the case journal.';target.append(note);}
    if(example){const note=document.createElement('p');note.textContent='This historical example uses its original times, rounded down to seconds. In a fresh local intake it demonstrates scoring during warm-up, not a confirmed incident.';target.append(note);}
    submit.textContent='Import '+parsed.rows+' records';submit.disabled=false;
  }catch(e){if(token===importPreviewId){target.textContent='';alert.textContent=e.message;}}
}
async function importLog(form){
  if(!importSelection||submitPending)return;
  const receipts=[], selection=importSelection, target=form.querySelector('#import-preview'), alert=form.querySelector('[role=alert]');
  const submit=form.querySelector('[type=submit]'), picker=form.querySelector('#log-file'), sample=form.querySelector('#sample-log');
  const summary=()=>{const c=receiptCounts(receipts);return c.visible+' new in workspace · '+c.alerts+' new alerts · '+c.duplicates+' duplicates · '+c.quarantined+' quarantined · '+c.journalOnly+' journal only · '+c.warmup+' warm-up scores';};
  try{
    submitPending=true;submit.disabled=picker.disabled=sample.disabled=true;alert.textContent='';
    for(const [i,group] of selection.groups.entries()){
      submit.textContent='Saving group '+(i+1)+' of '+selection.groups.length+'…';
      const result=await api('ingest/batch',{events:group});
      if(!Array.isArray(result.results)||result.results.length!==group.length)throw Error('Incomplete group receipt.');
      receipts.push(...result.results);importChanged=true;
    }
    if(receipts.some(r=>r.visible_in_workspace))setScope('Local intake');
    importSelection=null;target.textContent=summary();submit.textContent='Import complete';
    form.querySelector('[data-action=cancel]').textContent='Done';
  }catch(e){
    target.textContent=summary();alert.textContent=e.message+' Earlier groups may already be saved. Retrying the unchanged file is safe.';
    submit.textContent='Retry import';submit.disabled=false;
  }finally{submitPending=false;picker.disabled=sample.disabled=false;}
}
function render(body) {
  root.innerHTML=shell(state,body);
  document.title=(root.querySelector('h1')?.textContent || 'Workspace')+' · Tracepoint';
}
async function navigate({refresh=false}={}) {
  const hash=location.hash, next=route(hash), token=++state.request;
  const changed=previousHash!==hash;
  previousHash=hash; Object.assign(state,next);
  if (changed) {state.query='';state.status='all';state.pageNumber=1;state.node='';state.mapFilter='all';}
  if(modal.open) modal.close();
  readRequest?.abort();readRequest=new AbortController();
  const signal=readRequest.signal;
  if (!state.workspace || (next.id && changed)) render(busy());
  try {
    const path=['alerts','investigation'].includes(next.page)?'alerts':'hosts';
    let source=sourceScope(),workspace=state.workspace;
    if(refresh||!workspace||workspace.origin!==source) workspace=await api('workspace'+queryScope(source),undefined,signal);
    if(workspace.origins?.length && (!source || !workspace.origins.includes(source))) {
      source=workspace.origins.includes('LANL replay')?'LANL replay':workspace.origins[0];
      if(token!==state.request)return;
      setScope(source,true);
      workspace=await api('workspace'+queryScope(source),undefined,signal);
    }
    const readable = next.page !== 'investigation' || guidedCases(workspace).includes(next.id);
    const detail=next.id && readable ? await api(`${path}/${enc(next.id)}`+(path==='hosts'?queryScope(source):''),undefined,signal):null;
    if(next.page!=='investigation' && detail?.alert?.origin && detail.alert.origin!==source && token===state.request) {
      source=detail.alert.origin;setScope(source,true);
      workspace=await api('workspace'+queryScope(source),undefined,signal);
    }
    const readiness=workspace.mode==='pilot'?await api('readiness',undefined,signal).catch(()=>null):null;
    if(token!==state.request)return;
    Object.assign(state,{workspace,detail,readiness});
    render(view(state));
    if(changed) {window.scrollTo(0,0);document.querySelector('main')?.focus({preventScroll:true});}
  } catch(e) {
    if(token===state.request&&e.name!=='AbortError')render(errorView(e));
  }
}
function results() {
  const el=document.querySelector('#results');
  if(el)el.innerHTML=tableResults(state);
}
function updateGraph(focus=false) {
  const el=document.querySelector('#network');
  if(el)el.innerHTML=topology(state);
  if(focus) {
    const nxt=[...el.querySelectorAll('[data-node]')].find(n=>n.dataset.node===state.node);
    nxt?.focus({preventScroll:true});
  }
}
function formError(form,error) {
  const out=form.querySelector('[role=alert]');
  out.textContent=error.message || 'The request could not be completed.';
  if(error.status===409) {
    out.textContent+=' Reload the latest review before applying your change. Your note will be kept as a draft.';
    const button=document.createElement('button');button.type='button';button.className='button small';button.dataset.action='refresh';button.textContent='Reload case';out.append(' ',button);
  }
}
function selectGuideEvent(id, fromBranch) {
  if (state.page !== 'investigation' || !state.detail) return;
  const panel=document.querySelector('#guide-chronology');
  panel.innerHTML=chronology(state.detail,id);
  const focusTarget=fromBranch ? panel.querySelector('[data-guide-branch][aria-pressed="true"]') : panel.querySelector('select');
  focusTarget?.focus({preventScroll:true});
}
document.addEventListener('click',event=>{
  const branch=event.target.closest('[data-guide-branch]');
  if(branch) {selectGuideEvent(branch.dataset.guideBranch,true);return;}
  if(event.target.closest('.skip')) {event.preventDefault();document.querySelector('main')?.focus();return;}
  const node=event.target.closest('[data-node]');
  if(node) {state.node=node.dataset.node;updateGraph(true);return;}
  const action=event.target.closest('[data-action]')?.dataset.action;
  if(action==='review'&&state.detail) {
    showModal(reviewForm(state.detail.alert));
    if(reviewDrafts.has(state.id))modal.querySelector('textarea').value=reviewDrafts.get(state.id);
  }
  if(action==='add') {eventId=crypto.randomUUID();showModal(eventForm());}
  if(action==='import-log'){importSelection=null;showModal(importForm());}
  if(event.target.closest('#sample-log'))showLogPreview(null,true);
  if(action==='cancel')closeModal();
  if(action==='refresh') {
    if(modal.open && modal.querySelector('#review-form'))reviewDrafts.set(state.id,modal.querySelector('textarea').value);
    navigate({refresh:true});
  }
  if(action==='previous'||action==='next'){state.pageNumber+=action==='next'?1:-1;results();document.querySelector('#result-caption')?.focus();}
});
document.addEventListener('keydown',event=>{
  if((event.key==='Enter'||event.key===' ') && event.target.matches('[data-node]')) {
    event.preventDefault();state.node=event.target.dataset.node;updateGraph(true);
  }
});
document.addEventListener('input',event=>{
  if(event.target.id==='query'){state.query=event.target.value;state.pageNumber=1;results();}
});
document.addEventListener('change',event=>{
  if(event.target.id==='guide-event')selectGuideEvent(event.target.value,false);
  if(event.target.id==='log-file')showLogPreview(event.target.files[0]);
  if(event.target.id==='origin') {
    setScope(event.target.value);
    Object.assign(state,{query:'',status:'all',pageNumber:1,node:''});
    if(state.page==='investigation')location.hash=href('overview');else if(state.id)location.hash=href(state.page);else navigate({refresh:true});
  }
  if(event.target.id==='status'){state.status=event.target.value;state.pageNumber=1;results();}
  if(event.target.id==='map-filter'){state.mapFilter=event.target.value;state.node='';updateGraph();document.querySelector('#map-filter')?.focus();}
});
document.addEventListener('submit',async event=>{
  const form=event.target;
  if(form.id==='import-form'){event.preventDefault();await importLog(form);return;}
  if(!['review-form','event-form'].includes(form.id))return;
  event.preventDefault();if(submitPending)return;
  const fields=Object.fromEntries(new FormData(form)),button=form.querySelector('[type=submit]');
  const originalText=button.textContent,review=form.id==='review-form';
  let saved=false;
  try {
    submitPending=true;button.disabled=true;button.textContent='Saving…';
    form.querySelector('[role=alert]').textContent='';
    if(review) {
      const payload=reviewPayload(fields,state.detail.alert.revision);
      await api('alerts/'+enc(state.id)+'/review',payload);
      reviewDrafts.delete(state.id);
      message('Review saved to the case history.');
    } else {
      const body={event_id:eventId,source:fields.source.trim(),destination:fields.destination.trim(),
        account:fields.account.trim(),protocol:fields.protocol.trim(),outcome:fields.outcome};
      if(!body.source||!body.destination||!body.account||!body.protocol)throw new Error('Enter the source, destination, account and protocol.');
      const receipt=await api('ingest',body);
      const notice=intakeNotice(receipt);message(notice.message);
      if(notice.visible&&!state.id)setScope('Local intake');
    }
    saved=true;modal.close();await navigate({refresh:true});
  } catch(e){formError(form,e);}
  finally{submitPending=false;if(!saved){button.disabled=false;button.textContent=originalText;}}
});
window.addEventListener('hashchange',()=>navigate());
window.addEventListener('popstate',()=>{if(previousHash===location.hash)navigate({refresh:true});});
let checking=false;
async function checkWorkspace() {
  const clear=()=>!document.hidden&&!submitPending&&!modal.open&&!state.id&&state.workspace&&!state.query&&
    (!document.activeElement || ['BODY','MAIN','HTML'].includes(document.activeElement.tagName));
  if(checking||!clear())return;
  const token=state.request,source=sourceScope();
  try {
    checking=true;
    const fresh=await api('workspace'+queryScope(source));
    if(clear()&&token===state.request&&source===sourceScope()&&JSON.stringify(fresh)!==JSON.stringify(state.workspace)) {
      state.workspace=fresh;render(view(state));
    }
  } catch { /* Manual refresh exposes failures without disturbing the last usable view. */ }
  finally{checking=false;}
}
setInterval(checkWorkspace,15000);
let readingPilot=false;
async function checkPilot(){
  if(document.hidden||state.workspace?.mode!=='pilot'||readingPilot)return;
  readingPilot=true;
  try {
    state.readiness=await api('readiness').catch(()=>null);
    const status=document.querySelector('#pilot-readiness');
    if(status)status.innerHTML=readinessPanel(state.readiness);
    await checkWorkspace();
  }finally{readingPilot=false;}
}
setInterval(checkPilot,2000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)checkWorkspace();});
navigate();
