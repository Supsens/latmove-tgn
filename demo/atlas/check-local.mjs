import assert from "node:assert/strict";
import {localPaths} from "./localpaths.mjs";
const run=(spec,gate=false)=>{
  const events={},cases=[];
  for(const [time,source,destination,score=.9,success=true] of spec){
    const id=String(cases.length);
    events[id]={id,time,source,destination,success};
    cases.push({id,score});
  }
  return localPaths({events,cases},.5,gate);
};
const x=[1,"A","B"],y=[2,"B","C",.1],z=[3,"C","D"];
assert.equal(run([x,y,z],true).count,0);
assert.deepEqual(run([z,x,y]).rows[0].hosts,["A","B","C","D"]);
assert.equal(run([x,y,z]).count,1);
assert.equal(run([x,y,z]).rows[0].hits,2);
assert.equal(run([x,[1,"B","C"]]).count,0);
assert.equal(run([x,[2,"B","C",.9,false]]).count,0);
assert.equal(run([x,[2,"B","A"]]).count,0);
assert.equal(run([x,[2,"B","B"]]).count,0);
assert.equal(run([x,[1801,"B","C"]]).count,1);
assert.equal(run([x,[1802,"B","C"]]).count,0);
const many=Array.from({length:40},(_,i)=>[1,"src"+i,"B"]);
assert.equal(run([...many,y]).count,32);
assert.equal(run([...many,y]).clipped,true);
assert.equal(run([...many,y]).rows.length,10);
assert.equal(run(Array.from({length:8},(_,i)=>[i,"A"+i,"A"+(i+1)])).count,4);
console.log("Passed local path checks — order, alert gate, cycle, failure, time, width and depth.");

