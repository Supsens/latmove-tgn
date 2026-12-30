import {count,enc,esc,href,network} from './model.mjs';
import {icon} from './icons.mjs';

const slots=[[292,149],[142,84],[429,94],[428,218],[137,216],[287,50],[279,261],[63,143],[504,151],[79,42],[493,40],[501,266]];
function plot(nodes,edges,selected) {
  const degree=new Map(nodes.map(n=>[n.id,0]));
  for(const e of edges){degree.set(e.source,degree.get(e.source)+1);degree.set(e.destination,degree.get(e.destination)+1);}
  const sorted=[...nodes].sort((a,b)=>degree.get(b.id)-degree.get(a.id)||b.alert_count-a.alert_count||a.id.localeCompare(b.id));
  const points = new Map(sorted.map((n,i)=>[n.id,slots[i]]));
  // Move satellites into locally shorter routes, keeping the main hub in the center.
  const length=()=>edges.reduce((sum,e)=>{const [x,y]=points.get(e.source),[xx,yy]=points.get(e.destination);
    return sum+Math.hypot(xx-x,yy-y)*(e.alert_count?1.2:1);},0);
  for(let pass=0;pass<3;pass++)for(let i=1;i<sorted.length;i++)for(let j=i+1;j<sorted.length;j++){
    const a=sorted[i].id,b=sorted[j].id,ap=points.get(a),bp=points.get(b),old=length();
    points.set(a,bp);points.set(b,ap);
    if(length()>=old-.01){points.set(a,ap);points.set(b,bp);}
  }
  const defs=['normal','flag'].map(k=>`<marker id="arrow-${k}" viewBox="0 0 8 8" refX="6.6" refY="4" markerWidth="5.5" markerHeight="5.5" orient="auto"><path d="M1 1.3 6.7 4 1 6.7" fill="none" stroke="${k==='flag'?'#bd8041':'#7f9996'}" stroke-width="1.25"/></marker>`).join('');
  const lines=edges.map(e=>{
    const [x,y]=points.get(e.source),[xx,yy]=points.get(e.destination);
    const dx=xx-x,dy=yy-y,d=Math.hypot(dx,dy)||1,k=e.alert_count?'flag':'normal',r=e.destination===sorted[0].id?23:17;
    const path=e.source===e.destination?`M${x-12},${y-8}c-27,-32 36,-34 24,-4`:
      `M${x+dx/d*14},${y+dy/d*14}L${xx-dx/d*r},${yy-dy/d*r}`;
    return `<path d="${path}" class="edge ${k}" marker-end="url(#arrow-${k})"><title>${esc(e.source)} → ${esc(e.destination)} · ${count(e.event_count)} events</title></path>`;
  }).join('');
  const marks=sorted.map((n,i)=>{
    const [x,y]=points.get(n.id),active=selected===n.id,core=i===0,flag=n.alert_count>0,r=core?18:12;
    const name=String(n.id),short=name.length>10?name.slice(0,9)+'…':name;
    return `<g class="host-node ${flag?'flagged':''} ${core?'hub':''} ${active?'selected':''}" data-node="${esc(n.id)}" tabindex="0" role="button" aria-label="Select host ${esc(n.id)}" aria-pressed="${active}" transform="translate(${x} ${y})"><title>${esc(name)} · ${count(n.event_count)} events</title><circle class="halo" r="${r+5}"/><circle class="point" r="${r}"/><g transform="translate(${-r*.55},${-r*.55}) scale(${r*1.1/24})" stroke="currentColor" stroke-linecap="round" stroke-width="1.8" fill="none"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M9 21h6m-3-4v4"/></g><text y="${r+16}" text-anchor="middle">${esc(short)}</text></g>`;
  }).join('');
  return `<svg role="group" aria-label="Directed connections between observed hosts" viewBox="0 0 570 300" class="graph-svg"><defs>${defs}</defs>${lines}${marks}</svg>`;
}
export function topology(state) {
  const {hosts,links}=state.workspace,map=network(hosts,links,state.mapFilter);
  const selected=map.nodes.find(h=>h.id===state.node);
  return `<div class="panel-head"><div><h2>Host topology</h2><p>Directed authentication connections</p></div>
    <div class="map-selector">${icon('filter',15)}<select id="map-filter" aria-label="Filter host topology"><option value="all">All connections</option><option value="alerts" ${state.mapFilter==='alerts'?'selected':''}>Alert links</option></select>${icon('down',13)}</div></div>
    <div class="graph-canvas">${map.nodes.length?plot(map.nodes,map.edges,state.node):'<p class="empty-graph">No connections match this view.</p>'}</div>
    <div class="graph-key"><span><i class="line-key"></i>Observed connection</span><span><i class="line-key flagged"></i>Alert connection</span></div>
    <div class="graph-foot">${selected?`<div><strong>${esc(selected.id)}</strong> · ${count(selected.event_count)} events · ${count(selected.alert_count)} alerts</div><a class="text-link" href="${href('assets',selected.id)}">Inspect asset ${icon('arrow',14)}</a>`:`<span>${count(map.nodes.length)} of ${count(hosts.length)} hosts · ${count(map.edges.length)} connections</span><a class="text-link" href="#/assets">All assets ${icon('arrow',14)}</a>`}</div>`;
}
