import {count,enc,esc,href,labels,originLabel,timeLabel} from './model.mjs';
import {brandMark,icon} from './icons.mjs';
import {topology} from './topology.mjs';

import {investigationEntry, investigationView} from './investigation.mjs';

const nav=[['overview','Overview','overview'],['alerts','Alert inbox','inbox'],['assets','Assets','assets'],['activity','Activity','activity']];
const sectionName = page => nav.find(([id])=>id===page)?.[1]||'Workspace';
const button=(action,title,glyph,classes='')=>`<button type="button" data-action="${action}" class="button ${classes}">${icon(glyph,16)}${title}</button>`;
const link=(page,title)=>`<a class="text-link" href="${href(page)}">${title} ${icon('arrow',15)}</a>`;
const badge=status=>`<span class="badge ${Object.hasOwn(labels,status)?status:''}"><i></i>${esc(labels[status]||status)}</span>`;
const pair=a=>`<span class="pair"><b>${esc(a.source)}</b>${icon('arrow',13)}<b>${esc(a.destination)}</b></span>`;
const seen=a=>`${esc(timeLabel(a.timestamp,a.time_kind))}`;
const empty=(glyph,title,detail)=>`<div class="empty"><span class="empty-icon">${icon(glyph,22)}</span><div><strong>${title}</strong><p>${detail}</p></div></div>`;
const heading=(title,detail,actions='')=>`<div class="page-heading"><div><h1>${title}</h1><p>${detail}</p></div>${actions?`<div class="page-actions">${actions}</div>`:''}</div>`;
const actionsFor=state=>refresh()+(state.workspace?.mode==='pilot'?'':
  button('import-log','Import log','document')+button('add','Add event','plus','primary'));

export function readinessPanel(r) {
  if(!r)return '<strong>Pilot readiness unavailable.</strong> <span>Check the local process.</span>';
  const s=r.source, when=t=>t==null?'none':timeLabel(t,'unix_seconds');
  return `<div><strong>Passive pilot</strong> · <span>Model unavailable · rule-only leads</span></div>
    <div>Authorized auth spool: <strong>${esc(s.state)}</strong> · Journal: ${esc(r.storage)}
    · Watermark: ${esc(when(s.watermark))} · Last new observation: ${esc(when(s.last_arrival))}</div>
    <div>${count(s.delivered)} accepted · ${count(s.duplicates)} duplicates · ${count(s.rejects)} rejects
    · ${count(s.conflicts)} conflicts · ${count(s.pending_files)} pending files · ${count(s.blocked_files)} blocked files</div>`;
}

export function shell(state,body) {
  const s=state.workspace?.summary,section=state.page==='investigation'?'Guided investigation':sectionName(state.page);
  const pilot=state.workspace?.mode==='pilot';
  const origin=state.workspace?.origin || (pilot?'Authorized auth spool':'LANL replay'),sources=state.workspace?.origins || [];
  const picker=sources.length>1?`<label class="source-picker">${icon('layers',15)}<span>Source</span><select id="origin" aria-label="Evidence source">${sources.map(id=>`<option value="${esc(id)}" ${origin===id?'selected':''}>${esc(originLabel(id))}</option>`).join('')}</select></label>`:'';
  return `<a href="#main" class="skip">Skip to content</a><aside class="rail"><a class="brand" href="#/overview" aria-label="Tracepoint overview">${brandMark}<span>Tracepoint</span></a>
    <nav aria-label="Main navigation">${nav.map(([id,label,glyph])=>`<a href="${href(id)}" aria-label="${label}" ${state.page===id?'aria-current="page"':''}>${icon(glyph,19)}<span>${label}</span>${id==='alerts'&&s?`<small>${count(s.open)}</small>`:''}</a>`).join('')}</nav>
    <div class="rail-bottom"><span class="source-icon">${icon('database',19)}</span><div><small>Evidence source</small><strong>${esc(originLabel(origin))}</strong></div></div></aside>
    <div class="main-shell"><header class="topbar"><div class="breadcrumbs"><span>Workspace</span>${icon('chevron',12)}<a href="${href(state.page==='missing'?'overview':state.page, state.page==='investigation'?state.id:'')}">${esc(section)}</a>${state.id?`${icon('chevron',12)}<b>Detail</b>`:''}</div><div class="utility-group">${picker}<div class="workspace-indicator"><i></i> ${pilot?'Private pilot':'Local workspace'}</div></div></header>
    <main id="main" tabindex="-1">${pilot?`<section class="panel pilot-readiness" id="pilot-readiness" aria-label="Pilot readiness">${readinessPanel(state.readiness)}</section>`:''}${body}</main></div>`;
}
export function busy(){return `<div class="loading" role="status"><span class="spinner"></span> Loading workspace…</div>`;}
export function errorView(error){return `${heading('Workspace unavailable','The requested data could not be loaded.')}<div class="panel feedback" role="alert"><p>${esc(error.message)}</p>${button('refresh','Try again','clock')}${link('overview','Return to overview')}</div>`;}
const refresh=()=>`<button type="button" class="button icon-button" data-action="refresh" aria-label="Refresh workspace" title="Refresh workspace">${icon('refresh',17)}</button>`;
function metrics(s) {
  const rows=[['Open alerts',s.open,'alert','amber'],['Under review',s.in_review,'clock','blue'],['Observed hosts',s.hosts,'assets','teal'],['Auth events',s.events,'activity','slate']];
  return `<div class="metrics">${rows.map(([name,value,glyph,color])=>`<section class="metric"><div class="metric-label"><span>${name}</span><i class="metric-icon ${color}">${icon(glyph,19)}</i></div><strong>${count(value)}</strong></section>`).join('')}</div>`;
}
function queue(alerts) {
  return `<section class="panel queue"><div class="panel-head"><div><h2>Recent alerts</h2><p>Latest cases${alerts.length?' · '+esc(originLabel(alerts[0].origin)):' in the inbox'}</p></div>${link('alerts','View all')}</div>
    ${alerts.length?`<div class="queue-rows">${alerts.slice(0,6).map(a=>`<a class="queue-row" href="${href('alerts',a.id)}"><div>${pair(a)}${badge(a.status)}</div><small><span>${esc(a.title)}</span><i></i><span>${seen(a)}</span></small></a>`).join('')}</div>`:empty('inbox','No alerts yet','New cases will appear here.')}</section>`;
}
function activityBody(rows) {
  return rows.length?`<div class="activity-list">${rows.map(a=>`<article class="activity-row"><span class="activity-marker">${icon('edit',15)}</span><div><div class="activity-title"><a href="${href('alerts',a.alert_id)}">${esc(a.title||a.alert_id)}</a>${badge(a.status)}</div><p class="note">${esc(a.note)}</p><small>${esc(a.assignee||'Unassigned')} · ${esc(timeLabel(a.created_at))}</small></div></article>`).join('')}</div>`:
    empty('clock','No review activity yet','Assign or review an alert to start the audit trail.');
}
function overview(state) {
  const w=state.workspace;
  const atlas=w.mode!=='pilot' && globalThis.document?.documentElement?.dataset?.atlas==='available';
  return `${heading('Operations overview','Investigate alerts and authentication activity across your workspace.',actionsFor(state))}
    ${atlas?`<section class="guide-entry" aria-labelledby="atlas-title"><div class="guide-symbol" aria-hidden="true">${icon('layers',26)}</div><div><h2 id="atlas-title">Tracepoint Atlas</h2><p>Compare model alerts with the recorded steps of held-out attack simulations.</p></div><a class="button" href="/research/atlas">Open Atlas ${icon('arrow',16)}</a></section>`:''}
  return `${heading('Operations overview','Investigate alerts and authentication activity across your workspace.',actionsFor(state))}
    ${w.mode!=='pilot'&&w.origin==='LANL replay'?`<section class="guide-entry" aria-labelledby="observed-title"><div class="guide-symbol" aria-hidden="true">${icon('layers',26)}</div><div><h2 id="observed-title">Verified authentication paths</h2><p>Follow two recorded service calls from the event log to the review queue.</p></div><a class="button" href="/research/observed">Inspect verified paths ${icon('arrow',16)}</a></section>`:''}
    ${investigationEntry(w)}
    ${w.mode!=='pilot'&&w.origin==='LANL replay'?`<section class="guide-entry" aria-labelledby="study-title"><div class="guide-symbol" aria-hidden="true">${icon('layers',26)}</div><div><h2 id="study-title">Archived authentication study</h2><p>Compare research models and inspect their ranked leads on recorded LANL sign-ins.</p></div><a class="button" href="/research/continuity">Explore archived study ${icon('arrow',16)}</a></section>`:''}
    ${metrics(w.summary)}<div class="work-grid"><section class="panel topology" id="network">${topology(state)}</section>${queue(w.alerts)}</div>
    <section class="panel recent-activity"><div class="panel-head"><div><h2>Recent activity</h2><p>Recorded case decisions and analyst notes</p></div>${link('activity','View activity')}</div>${activityBody(w.activity.slice(0,3))}</section>`;
}
function controls(state) {
  return `<div class="list-controls"><label class="search">${icon('search',17)}<input id="query" type="search" placeholder="${state.page==='assets'?'Search host ID':'Search '+(state.page==='alerts'?'alerts or hosts':'activity')}" aria-label="Search ${state.page}" value="${esc(state.query)}"></label>${state.page==='alerts'?`<label class="select-label">Status<select id="status"><option value="all">All statuses</option>${Object.entries(labels).map(([id,name])=>`<option value="${id}" ${state.status===id?'selected':''}>${name}</option>`).join('')}</select></label>`:''}</div>`;
}
function assetRows(rows) {return `<table><thead><tr><th>Host ID</th><th>Auth events</th><th>Linked alerts</th><th><span class="sr-only">Inspect</span></th></tr></thead><tbody>${rows.map(h=>`<tr><td><a class="cell-link mono" href="${href('assets',h.id)}">${icon('monitor',16)} ${esc(h.id)}</a></td><td>${count(h.event_count)}</td><td>${count(h.alert_count)}</td><td><a class="row-arrow" href="${href('assets',h.id)}" aria-label="Inspect ${esc(h.id)}">${icon('chevron',15)}</a></td></tr>`).join('')}</tbody></table>`;}
function alertRows(rows){return `<table><thead><tr><th>Alert</th><th>Connection</th><th>Status</th><th>Assignee</th><th>Observed</th></tr></thead><tbody>${rows.map(a=>`<tr><td><a class="cell-link" href="${href('alerts',a.id)}">${esc(a.title)}</a><small>${esc(originLabel(a.origin))} · ${esc(a.id)}</small></td><td>${pair(a)}</td><td>${badge(a.status)}</td><td>${esc(a.assignee||'Unassigned')}</td><td class="nowrap">${seen(a)}</td></tr>`).join('')}</tbody></table>`;}
export function tableResults(state) {
  const {workspace:w,page,status,query}=state, q=query.trim().toLowerCase(),size=15;
  const rows=(page==='assets'?w.hosts:page==='alerts'?w.alerts:w.activity).filter(r=>{
    if(page==='alerts'&&status!=='all'&&r.status!==status)return false;
    const fields=page==='assets'?[r.id]:[r.title,r.id,r.alert_id,r.source,r.destination,r.assignee,r.note,r.status,r.origin];
    return !q||fields.some(f=>String(f??'').toLowerCase().includes(q));
  });
  const total=rows.length,num=Math.max(1,Math.min(state.pageNumber,Math.ceil(total/size))),list=rows.slice((num-1)*size,num*size);
  if(!total)return q||status!=='all'?empty('search','No matches','Try a different search or status.'):page==='activity'?activityBody([]):empty(page==='assets'?'assets':'inbox',page==='assets'?'No observed hosts':'No alerts','Recorded evidence will appear here.');
  const result=page==='activity'?activityBody(list):`<div class="table-scroll">${page==='assets'?assetRows(list):alertRows(list)}</div>`;
  return `${result}<div class="pager"><span id="result-caption" tabindex="-1">${count((num-1)*size+1)}–${count(Math.min(num*size,total))} of ${count(total)}</span><div><button class="button small" data-action="previous" ${num<=1?'disabled':''}>Previous</button><button class="button small" data-action="next" ${num*size>=total?'disabled':''}>Next</button></div></div>`;
}
function listView(state){
  const title=sectionName(state.page),text={alerts:'Investigate and track cases from detection through closure.',assets:'Inspect observed hosts, their connections, and linked alerts.',activity:'Review the recorded decisions made across the workspace.'}[state.page];
  return `${heading(title,text,actionsFor(state))}<section class="panel list-panel">${controls(state)}<div id="results">${tableResults(state)}</div></section>`;
}
function eventsTable(rows,primaryId) {
  const ordered=[...rows].sort((a,b)=>Number(String(b.id)===String(primaryId))-Number(String(a.id)===String(primaryId)) || Number(b.timestamp)-Number(a.timestamp));
  return rows.length?`<div class="table-scroll"><table class="evidence-table"><thead><tr><th>Observed</th><th>Connection</th><th>Account</th><th>Protocol</th><th>Outcome</th></tr></thead><tbody>${ordered.map(e=>`<tr class="${String(e.id)===String(primaryId)?'trigger-row':''}"><td data-label="Observed" class="nowrap">${seen(e)}<small>${String(e.id)===String(primaryId)?'<strong>Trigger event</strong> · ':''}${esc(originLabel(e.origin))}</small>${e.source_ref?`<small>Event ${esc(e.id)}</small><small>Available ${esc(timeLabel(e.available_at,'unix_seconds'))}</small>`:''}</td><td data-label="Connection">${pair(e)}</td><td data-label="Account" class="mono">${esc(e.account||'—')}</td><td data-label="Protocol">${esc(e.protocol||'—')}</td><td data-label="Outcome">${esc(e.outcome||'Unknown')}</td></tr>`).join('')}</tbody></table></div>`:empty('document','No linked evidence','There are no authentication events linked to this record.');
}
function panel(title,subtitle,body){return `<section class="panel detail-section"><div class="panel-head"><div><h2>${title}</h2>${subtitle?`<p>${subtitle}</p>`:''}</div></div>${body}</section>`;}
function hostLink(id){return `<a class="host-link" href="${href('assets',id)}">${icon('monitor',16)} ${esc(id)}</a>`;}
function sequencePanel(detail) {
  const {alert,events,sequence_context:context}=detail;
  const byId=new Map(events.map(e=>[e.id,e])), trigger=byId.get(context.trigger_event_id);
  const earlier=context.predecessor_event_ids.map(id=>byId.get(id));
  const source=alert.origin==='LANL replay'?'Archived LANL authentication sample':esc(originLabel(alert.origin));
  const cell=e=>`${pair(e)}<small>${seen(e)} · ${esc(e.outcome||'Unknown outcome')}</small><small>Event ${esc(e.id)}</small>`;
  const rows=earlier.length?`<div class="table-scroll"><table class="evidence-table"><thead><tr><th>Earlier observation</th><th>Case trigger</th></tr></thead><tbody>${earlier.map(e=>`<tr><td data-label="Earlier event">${cell(e)}</td><td data-label="Case trigger">${cell(trigger)}</td></tr>`).join('')}</tbody></table></div>`:
    empty('document','No qualifying predecessor','None of the linked records ends at the trigger source strictly earlier within one hour across three distinct hosts.');
  return panel('Observed two-hop context',`${source} · ${count(earlier.length)} candidate predecessor observation${earlier.length===1?'':'s'} in the previous hour. Initial access is unknown. A shared host and an earlier timestamp do not establish movement or a common actor.`,rows);
}
function caseView({detail:d}) {
  const a=d.alert;
  return `<a class="back-link" href="#/alerts">${icon('back',14)} Alert inbox</a>
   ${heading(esc(a.title),`Case ${esc(a.id)} · ${esc(originLabel(a.origin))}`,`<a class="button" download href="/api/ops/alerts/${enc(a.id)}/export">${icon('export',16)}Export case</a>`+button('review','Update review','edit','primary'))}
   <section class="panel case-summary"><div class="case-facts"><div><small>Status</small>${badge(a.status)}</div><div><small>Assignee</small><strong>${esc(a.assignee||'Unassigned')}</strong></div><div><small>Observed</small><strong>${seen(a)}</strong></div>${a.detector?`<div><small>Detector</small><strong>${esc(a.detector)}</strong></div>`:''}</div>
   <div class="connection-strip"><div><small>Source host</small>${hostLink(a.source)}</div>${icon('arrow',22)}<div><small>Destination host</small>${hostLink(a.destination)}</div></div>
   <div class="reason"><strong>Why this alert was raised</strong><p>${esc(a.reason||'No reason was supplied.')}</p>${Number.isFinite(a.score)&&Number.isFinite(a.threshold)?`<dl class="decision"><div><dt>Event score</dt><dd>${esc(a.score)}</dd></div><div><dt>Decision threshold</dt><dd>${esc(a.threshold)}</dd></div></dl>`:''}</div></section>
   ${panel('Authentication evidence',`${count(d.events.length)} linked observations${a.time_kind==='lanl_elapsed_seconds'?' · replay times are elapsed from dataset start':''}`,eventsTable(d.events,a.event_id))}
   ${sequencePanel(d)}
   ${panel('Case history','Saved review notes and assignment changes',activityBody([...(d.history||[])].reverse()))}`;
}
function assetView({detail:d,workspace:w}) {
  const h=d.host;
  const neighbors=w.links.filter(e=>e.source===h.id||e.destination===h.id);
  const connections=neighbors.length?`<div class="neighbor-list">${neighbors.map(e=>{
    const other=e.source===h.id?e.destination:e.source,dir=e.source===h.id?'To':'From';
    return `<a href="${href('assets',other)}">${dir} <b>${esc(other)}</b> · ${count(e.event_count)} ${e.event_count===1?'event':'events'}</a>`;
  }).join('')}</div>`:empty('network','No recorded connections','No incoming or outgoing links are available.');
  return `<a class="back-link" href="#/assets">${icon('back',14)} Assets</a>${heading(esc(h.id),'Observed host and linked authentication evidence.',refresh())}
    <div class="asset-counts"><div><small>Auth events</small><strong>${count(h.event_count)}</strong></div><div><small>Linked alerts</small><strong>${count(h.alert_count)}</strong></div></div>
    ${panel('Connected hosts','Directly observed neighbors in this evidence source',connections)}
    ${panel('Linked alerts','Cases involving this host',d.alerts.length?`<div class="table-scroll">${alertRows(d.alerts)}</div>`:empty('inbox','No linked alerts','This host has no associated case.'))}
    ${panel('Authentication evidence','Incoming and outgoing observations',eventsTable(d.events))}`;
}
export function view(state) {
  if(state.page==='missing')return `${heading('Page not found','This workspace link does not point to a page.')}${link('overview','Go to overview')}`;
  if(state.page==='overview')return overview(state);
  if(state.page==='investigation')return investigationView(state);
  if(state.id)return state.page==='alerts'?caseView(state):assetView(state);
  return listView(state);
}
const cancel=()=>`<button type="button" class="button" data-action="cancel">Cancel</button>`;
function modalHeader(title,description){return `<div class="modal-head"><div><h2 id="dialog-title">${title}</h2><p>${description}</p></div><button type="button" class="button icon-button" aria-label="Close dialog" data-action="cancel">${icon('close',17)}</button></div>`;}
export function reviewForm(a) {
  return `${modalHeader('Update review',`Case ${esc(a.id)} · revision ${count(a.revision)}`)}<form id="review-form"><div class="form-body"><div class="form-pair"><label>Status<select name="status" data-initial-focus>${Object.entries(labels).map(([id,name])=>`<option value="${id}" ${a.status===id?'selected':''}>${name}</option>`).join('')}</select></label><label>Assignee<input name="assignee" placeholder="Unassigned" maxlength="80" value="${esc(a.assignee)}"></label></div><label>Review note <span class="required">Required</span><textarea name="note" rows="4" required maxlength="1000" placeholder="Record the evidence and your decision."></textarea></label><p role="alert" class="form-error"></p></div><div class="modal-footer">${cancel()}<button type="submit" class="button primary">${icon('check',16)}Save review</button></div></form>`;
}
export function eventForm(){
  return `${modalHeader('Add authentication event','Submit a local observation for processing.')}<form id="event-form"><div class="form-body"><div class="form-pair"><label>Source host<input name="source" required maxlength="128" data-initial-focus></label><label>Destination host<input name="destination" required maxlength="128"></label></div><label>Account<input name="account" required maxlength="128"></label><div class="form-pair"><label>Protocol<input name="protocol" required maxlength="64" placeholder="e.g. Kerberos"></label><label>Outcome<select name="outcome"><option value="success">Success</option><option value="failure">Failure</option><option value="unknown">Unknown</option></select></label></div><p class="field-hint">The event uses the server’s submission time.</p><p role="alert" class="form-error"></p></div><div class="modal-footer">${cancel()}<button type="submit" class="button primary">${icon('plus',16)}Add event</button></div></form>`;
}
