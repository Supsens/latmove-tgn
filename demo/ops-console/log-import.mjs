import {esc} from './model.mjs';
export const fileLimit=1024*1024;
const fields=['event_id','source','destination','account','protocol','outcome','timestamp'];
const validFields=new Set([...fields,'logon_type']);
export function decodeLog(text) {
  if(new TextEncoder().encode(text).length>fileLimit) throw Error('Choose a JSONL file of 1 MiB or less, or use the bulk connector.');
  let previous=-1, rows=0; const groups=[],ids=new Set(),hosts=new Set();
  for(const [i,line] of text.replace(/^\uFEFF/,'').split(/\r?\n/).entries()){
    if(!line.trim())continue;
    const fail=why=>{throw Error('Line '+(i+1)+': '+why);};
    let row;try{row=JSON.parse(line);}catch{fail('expected one JSON object per line.');}
    if(!row||Array.isArray(row)||typeof row!=='object'||fields.some(k=>!Object.hasOwn(row,k))
        ||Object.keys(row).some(k=>!validFields.has(k)))fail('missing or unexpected fields. Only authentication metadata is accepted.');
    if(typeof row.event_id!=='string'||!/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}$/.test(row.event_id)
        ||ids.has(row.event_id))fail('each record needs its own stable event_id.');
    if(!Number.isSafeInteger(row.timestamp)||row.timestamp<0||row.timestamp>253402300799||row.timestamp<previous)
      fail('use whole Unix seconds in chronological order.');
    for(const k of ['source','destination','account','protocol',...(row.logon_type===undefined?[]:['logon_type'])])
      if(typeof row[k]!=='string'||!row[k].trim()||[...row[k]].length>128||/[\u0000-\u001f\u007f-\u009f]/u.test(row[k]))fail('invalid host, account or protocol label.');
    if(!['success','failure','unknown'].includes(row.outcome))fail('unknown outcome; use success, failure or unknown.');
    if(++rows>2000)fail('use the bulk connector for files over 2,000 records.');
    if(previous!==row.timestamp)groups.push([]);
    if(groups.at(-1).length>=512)fail('at most 512 records may share one second.');
    groups.at(-1).push(row);previous=row.timestamp;ids.add(row.event_id);
    hosts.add(row.source);hosts.add(row.destination);
  }
  if(!rows)throw Error('The file contains no authentication records.');
  return {groups,rows,hosts:hosts.size};
}
export function receiptCounts(receipts){
  const counts={visible:0,duplicates:0,quarantined:0,journalOnly:0,warmup:0,alerts:0};
  for(const r of receipts){
    if(r.duplicate)counts.duplicates++;
    else if(r.status==='quarantined')counts.quarantined++;
    else if(!r.visible_in_workspace)counts.journalOnly++;
    else {counts.visible++;counts.alerts+=r.alert_ids.length;if(r.detector?.warm_up)counts.warmup++;}
  }
  return counts;
}
export function importForm(){
  return '<div class="modal-head"><div><h2 id="dialog-title">Import authentication log</h2><p>Review the records before adding them to this workspace.</p></div></div><form id="import-form"><div class="form-body"><label>Authentication file (JSONL or Windows XML)<input type="file" id="log-file" accept=".jsonl,.ndjson,.xml,application/x-ndjson,application/xml,text/xml" data-initial-focus></label><p class="field-hint">Up to 2,000 events or 1 MiB. Windows sign-in exports are pseudonymized locally; JSONL must already use aliases.</p><button type="button" class="button small" id="sample-log">Preview five-record example</button><details><summary>Supported records</summary><p class="field-hint">Windows: Security log export in XML, event IDs 4624 and 4625. Other types and incomplete records are counted and skipped. No live collection or EVTX support.</p><p class="field-hint">JSONL: event_id, timestamp (Unix seconds), source, destination, account, protocol, outcome; optional logon_type. Sort by time and keep stable IDs for safe retries.</p></details><div class="import-preview" id="import-preview" aria-live="polite"></div><p class="form-error" role="alert"></p></div><div class="modal-footer"><button class="button" type="button" data-action="cancel">Close</button><button type="submit" class="button primary" disabled>Import records</button></div></form>';
}
export function preview(source,data){
  const row=data.groups[0][0];
  return '<b>'+esc(source)+'</b><p>'+data.rows+' records · '+data.hosts+' hosts · '+data.groups.length+' timestamp groups</p><p>First observation: '+esc(row.source)+' → '+esc(row.destination)+' ('+esc(row.outcome)+').</p>';
}
