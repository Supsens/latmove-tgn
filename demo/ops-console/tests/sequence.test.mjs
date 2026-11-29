import test from 'node:test';
import assert from 'node:assert/strict';
import {view} from '../views.mjs';

const trigger={id:'t',source:'M',destination:'D',timestamp:86500,origin:'LANL replay',
  time_kind:'lanl_elapsed_seconds',outcome:'success'};
const earlier={...trigger,id:'p<1',source:'S',destination:'M',timestamp:86401,outcome:'failure'};
function render(ids) {
  return view({page:'alerts',id:'case',detail:{alert:{...trigger,id:'case',event_id:'t',title:'Review',
    status:'open'},events:[earlier,trigger],history:[],sequence_context:{initial_access:'unknown',
    window_seconds:3600,trigger_event_id:'t',predecessor_event_ids:ids}}});
}
test('case distinguishes the first observed record from initial access, including empty cases',()=>{
  const present=render(['p<1']);
  const section=present.split('Observed two-hop context')[1]?.split('</section>')[0]||'';
  assert.match(section,/Initial access is unknown/i);
  assert.match(section,/archived LANL authentication/i);
  assert.ok(section.includes('p&lt;1') && !section.includes('p<1'));
  assert.ok(section.indexOf('Day 2 · 00:00:01') < section.indexOf('Day 2 · 00:01:40'));
  assert.match(section,/failure/i);
  assert.match(render([]),/No qualifying predecessor/);
});
