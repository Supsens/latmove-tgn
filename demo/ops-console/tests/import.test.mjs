import test from 'node:test';
import assert from 'node:assert/strict';
import {decodeLog, receiptCounts} from '../log-import.mjs';
const record=(id,at)=>({event_id:id,timestamp:at,source:'A',destination:'B',account:'alias',protocol:'SSH',outcome:'success'});
const lines=rows=>rows.map(r=>JSON.stringify(r)).join('\n');
test('group simultaneous events without changing timestamps or discarding stable IDs',()=>{
  const data=decodeLog(lines([record('x',10),record('y',10),record('z',12)]));
  assert.deepEqual(data.groups.map(g=>g.map(r=>r.event_id)),[['x','y'],['z']]);
});
test('preflight rejects hidden fields, invalid ordering and oversized groups before sending',()=>{
  for(const values of [[{...record('x',10),password:'private'}],[record('x',10),record('x',10)],
    [record('x',10),record('y',9)],Array.from({length:513},(_,i)=>record('u'+i,10))]){
    assert.throws(()=>decodeLog(lines(values)),/line|512/i);
  }
});
test('receipt distinguishes warm-up, repeats, quarantine and actual new cases',()=>{
  assert.deepEqual(receiptCounts([{visible_in_workspace:true,status:'scored',alert_ids:[],detector:{warm_up:true}},
    {duplicate:true,visible_in_workspace:true,alert_ids:['unchanged']},
    {status:'quarantined',visible_in_workspace:false,alert_ids:[]},
    {visible_in_workspace:true,status:'scored',alert_ids:['new']}]),
    {visible:2,duplicates:1,quarantined:1,journalOnly:0,warmup:1,alerts:1});
});
