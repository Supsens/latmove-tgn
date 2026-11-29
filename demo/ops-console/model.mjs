export const labels = Object.freeze({open:'Open',in_review:'In review',escalated:'Escalated',closed:'Closed'});
export const enc = encodeURIComponent;
export const href = (page,id='') => '#/'+page+(id ? '/'+enc(id) : '');
export const esc = value => String(value ?? '').replace(/[<>&"']/g, s=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[s]));
export const count = value => new Intl.NumberFormat().format(value ?? 0);

export function route(hash) {
  const [page = 'overview', raw = '', extra] = hash.replace(/^#\/?/, '').split('/');
  try {
    if (extra !== undefined || (raw && !['assets','alerts','investigation'].includes(page)) ||
        !['','overview','assets','alerts','activity','investigation'].includes(page)) throw new Error();
    return {page:page || 'overview', id:decodeURIComponent(raw)};
  } catch { return {page:'missing',id:''}; }
}

export function timeLabel(value, kind) {
  if (value === null || value === undefined || value === '') return 'Time unavailable';
  const s = Number(value);
  if (kind === 'lanl_elapsed_seconds' && Number.isFinite(s)) {
    const clock = [s%86400/3600,s%3600/60,s%60].map(v=>String(Math.floor(v)).padStart(2,'0')).join(':');
    return `Day ${Math.floor(s/86400)+1} · ${clock}`;
  }
  const date = Number.isFinite(s) ? new Date(s*1000) : new Date(value);
  return Number.isNaN(+date) ? 'Time unavailable' : new Intl.DateTimeFormat(undefined,
    {year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(date);
}

export function originLabel(origin) {
  if (!origin) return 'Unspecified source';
  return /lanl/i.test(origin) ? 'LANL replay' : String(origin).replace(/[_-]/g,' ');
}
export function intakeNotice(receipt) {
  const visible=receipt.visible_in_workspace!==false && receipt.status!=='quarantined';
  if(!visible)return {visible,message:`Saved to intake only; not shown in the workspace.${receipt.reason?' '+String(receipt.reason):''}`};
  const n=receipt.alert_ids?.length??0;
  const lead=receipt.duplicate?'Event already recorded.':receipt.status==='unscored'?'Event recorded without a detector score.':'Event recorded.';
  return {visible,message:`${lead} ${n ? n+' linked alert'+(n===1?'':'s')+'.' : 'No new alert.'}`};
}
export function reviewPayload(fields,revision) {
  const note = String(fields.note || '').trim(), assignee = String(fields.assignee || '').trim();
  if (!note || note.length>1000) throw new Error('Add a review note of 1–1,000 characters.');
  if (assignee.length>80) throw new Error('Keep the assignee name under 81 characters.');
  if (!Object.hasOwn(labels,fields.status)) throw new Error('Choose a valid review status.');
  return {status:fields.status,note,assignee,expected_revision:revision};
}

export function network(hosts,links,filter,limit=12) {
  const rows = new Map(hosts.map(h=>[h.id,h]));
  const candidates = links.filter(e=>rows.has(e.source)&&rows.has(e.destination)&&(filter!=='alerts'||e.alert_count>0));
  // Keep connected neighborhoods readable, without inventing edges or endpoints.
  const ranked = [...candidates].sort((a,b)=>Number(Boolean(b.alert_count))-Number(Boolean(a.alert_count))
    || b.event_count-a.event_count || a.source.localeCompare(b.source));
  const selected = new Set();
  let offset=0;
  while (selected.size < limit && offset<ranked.length) {
    const next = ranked.find(e=>(selected.has(e.source)||selected.has(e.destination))
      &&(!selected.has(e.source)||!selected.has(e.destination)));
    const edge = next || ranked[offset++];
    if (selected.size===limit-1 && !selected.has(edge.source)&&!selected.has(edge.destination) && edge.source!==edge.destination) continue;
    selected.add(edge.source); selected.add(edge.destination);
  }
  const nodes = [...selected].map(id=>rows.get(id));
  const edges = candidates.filter(e=>selected.has(e.source)&&selected.has(e.destination));
  return {nodes,edges,total:candidates.length};
}

export async function api(path, body,signal) {
  const response = await fetch('/api/ops/'+path,{method:body ? 'POST' : 'GET',cache:'no-store',signal,
    headers:body?{'Content-Type':'application/json',Accept:'application/json'}:{Accept:'application/json'},
    ...(body ? {body:JSON.stringify(body)} : {})});
  if (!response.ok) {
    const json=await response.json().catch(()=>({}));
    const detail=typeof json.detail==='string' ? json.detail : Array.isArray(json.detail)
      ? json.detail.map(row=>row.msg).filter(Boolean).join('; ') : null;
    const e = new Error(detail || `The workspace returned HTTP ${response.status}.`);
    e.status=response.status; throw e;
  }
  return response.json();
}
