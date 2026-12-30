import {graphScore,simulate} from "./temporal.mjs";
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";

const model=JSON.parse(readFileSync(new URL("../../research/atlas_joint/joint.json",import.meta.url),"utf8"));
let maximum=0, flags=0;
for (const record of model.cases) {
  for (const mask of ["","noFlow","noSource","noDestination"]) {
    const actual=graphScore(model,model.events[record.id],record.history,model.events,mask);
    const expected=record[mask||"score"];
    maximum=Math.max(maximum,Math.abs(actual-expected));
    assert.ok(Math.abs(actual-expected)<1e-5);
    if(!mask) {
      assert.equal(actual>=model.threshold,expected>=model.threshold);
      flags+=Number(actual>=model.threshold);
    }
  }
}
assert.equal(flags,230);
const e={kind:"auth",time:1800,source:"A",destination:"B",auth:"Kerberos",logon:"Network",success:true};
const f={kind:"flow",end:0,source:"A",destination:"B",bytes:512,protocol:"TCP"};
const rows=[e,{...e,source:"C"},f,{...f,end:1800},{...f,end:0,source:"B",destination:"A"},{...e,time:1801}];
const first=simulate(model,rows.map(r=>JSON.stringify(r)).join("\n"));
const follow=first.cases.find(c=>c.id==="local-0006");
assert.equal(first.events["local-0001"].bytes,512);
assert.equal(first.events["local-0006"].bytes,512);
assert.equal(first.events["local-0002"].bytes,0);
assert.equal(follow.history[1].length,2);
assert.equal(first.cases.find(c=>c.id==="local-0002").history[1].length,0);
assert.throws(()=>simulate(model,JSON.stringify({...e,label:true})));
console.log({examples:model.cases.length,forwardPasses:model.cases.length*4,flags,maximum});
