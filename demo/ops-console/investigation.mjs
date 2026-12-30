import {count, esc, href, timeLabel} from './model.mjs';
import {icon} from './icons.mjs';

const caseIds = ['13438830', '12428700'];

export function guidedCases(workspace) {
  if (workspace?.mode === 'pilot' || workspace?.origin !== 'LANL replay') return [];
  return caseIds.filter(id => workspace.alerts.some(a => a.id === id && a.origin === workspace.origin));
}

export function investigationEntry(workspace) {
  const [first] = guidedCases(workspace);
  if (!first) return '';
  return `<section class="guide-entry" aria-labelledby="guide-entry-title">
    <div class="guide-symbol" aria-hidden="true">${icon('network', 26)}</div>
    <div><h2 id="guide-entry-title">Trace an archived sign-in</h2>
      <p>Follow the observed connections into a flagged host and inspect the evidence behind each step.</p></div>
    <a class="button" href="${href('investigation', first)}">Open guided investigation ${icon('arrow',16)}</a></section>`;
}

function observedEvent(event, label) {
  return `<article class="guide-event"><h3>${label}</h3>
    <div class="guide-connection"><span>${esc(event.source)}</span><span aria-label="to">→</span><span>${esc(event.destination)}</span></div>
    <p>${esc(timeLabel(event.timestamp,event.time_kind))}</p>
    <dl><div><dt>Event ID</dt><dd><code>${esc(event.id)}</code></dd></div>
    <div><dt>Account</dt><dd>${esc(event.account || 'Unavailable')}</dd></div>
    <div><dt>Protocol</dt><dd>${esc(event.protocol || 'Unavailable')}</dd></div>
    <div><dt>Outcome</dt><dd>${esc(event.outcome || 'Unavailable')}</dd></div></dl></article>`;
}

function branchDiagram(earlier, trigger, selected) {
  const choices = earlier.map(event => `<li><button type="button" data-guide-branch="${esc(event.id)}"
    aria-pressed="${event.id === selected.id}"><strong>${esc(event.source)} → ${esc(event.destination)}</strong>
    <small>Event ${esc(event.id)}</small></button></li>`).join('');
  return `<figure class="guide-branches"><figcaption>Connections into the trigger</figcaption>
    <div class="branch-map ${earlier.length ? '' : 'without-edge'}">
      ${earlier.length ? `<ul aria-label="Candidate earlier observations">${choices}</ul>` :
        '<div class="branch-missing">Earlier link unavailable</div>'}
      <div class="branch-target"><small>Case trigger</small><strong>${esc(trigger.source)} → ${esc(trigger.destination)}</strong>
        <small>Event ${esc(trigger.id)}</small></div>
    </div></figure>`;
}

export function chronology(detail, selectedId) {
  const context = detail.sequence_context;
  const events = new Map(detail.events.map(event => [event.id, event]));
  const trigger = events.get(context?.trigger_event_id);
  const ids = context?.predecessor_event_ids;
  if (!trigger || !Array.isArray(ids) || ids.some(id => !events.has(id))) {
    return '<p role="status">The linked chronology is incomplete in this case record.</p>';
  }
  const selected = events.get(ids.includes(selectedId) ? selectedId : ids[0]);
  const chooser = ids.length > 1 ? `<label class="guide-chooser">Earlier observation
    <select id="guide-event" aria-label="Earlier observation">${ids.map(id => {
      const event = events.get(id);
      return `<option value="${esc(id)}" ${id === selected.id ? 'selected' : ''}>${esc(event.source)} → ${esc(event.destination)} · ${esc(id)}</option>`;
    }).join('')}</select></label>` : '';
  const gap = `<article class="guide-event guide-gap"><h3>Earlier observation</h3><strong>No qualifying predecessor</strong>
    <p>None of the linked observations reached ${esc(trigger.source)} strictly earlier within one hour across three distinct hosts.</p></article>`;
  const timing = selected ? `${count(trigger.timestamp-selected.timestamp)} seconds before trigger` : 'Preceding link unavailable';
  return `<div class="guide-panel-head"><div><h2>Observation sequence</h2>
    <p>${count(ids.length)} qualifying earlier observation${ids.length === 1 ? '' : 's'} · one-hour lookback</p></div>${chooser}</div>
    ${branchDiagram(ids.map(id => events.get(id)), trigger, selected)}
    <div class="guide-timeline">${selected ? observedEvent(selected, 'Earlier observation') : gap}
      <div class="guide-interval"><span aria-hidden="true">→</span>${timing}</div>
      ${observedEvent(trigger,'Case trigger')}</div>
    <p class="guide-caption">${selected ? 'The earlier sign-in ends at the host that issued the trigger sign-in. Timing and a shared host alone cannot establish a common actor.' : 'An earlier sign-in may fall outside this sample. Initial access remains unknown.'}</p>`;
}

export function investigationView({workspace, id, detail}) {
  const ids = guidedCases(workspace);
  const switches = ids.map(caseId => `<a href="${href('investigation',caseId)}" ${caseId===id?'aria-current="page"':''}>Case ${esc(caseId)}</a>`).join('');
  const valid = ids.includes(id) && detail?.alert?.origin === workspace.origin && detail.alert.id === id;
  return `<a class="back-link" href="#/overview">${icon('back',14)} Operations overview</a>
    <div class="page-heading"><div><h1>Guided investigation</h1><p>Compare the evidence available before two archived authentication alerts.</p></div></div>
    ${switches ? `<nav class="guide-switch" aria-label="Archived investigations">${switches}</nav>` : ''}
    ${valid ? `<section class="panel guide-panel" id="guide-chronology">${chronology(detail)}</section>
    <div class="guide-handoff"><div><h2>Review case ${esc(id)}</h2><p>Inspect the remaining records, save a disposition or export the case.</p></div>
    <a class="button primary" href="${href('alerts',id)}">Open full case ${icon('arrow',16)}</a></div>` :
    '<p class="panel feedback" role="status">This archived investigation is unavailable in the selected source.</p>'}`;
}

