// Independent test of the portable browser model against Python's recorded experiment.
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import {explain,featureExtractor,parseLog,scoreBlock} from "./scoring.mjs";

const read = path=>JSON.parse(readFileSync(new URL("../../"+path,import.meta.url),"utf8"));
const data = read("research/tracepoint_atlas/results/atlas.json");
const local = read("research/tracepoint_atlas/results/local-model.json");
const full = read("artifacts/observed-edition/path-model.json");
let blocks=0,candidates=0,checks=0,queues=0,maxError=0;
for (const c of data.captures) {
  for (const block of c.blocks) {
    // Discard all labels and rebuild the input in reverse order.
    const log = block.events.map(e=>JSON.stringify({event_id:e.id,timestamp_ns:e.time,
      source_host:e.from,destination_host:e.to,block_id:block.id,authentication_type:e.auth,
      outcome:e.outcome,principal:e.principal})).reverse().join("\n");
    const rebuilt = await scoreBlock(parseLog(log), local);
    const index=new Map(rebuilt.pairs.map(p=>[p.id,p]));
    assert.equal(index.size,block.candidates);
    const compute=featureExtractor(block.events);
    for(const pair of block.pairs) {
      const p=index.get(pair.id);
      assert.ok(p);
      assert.equal(p.truth,null);
      assert.equal(p.gapNs,pair.gapNs);
      const fitted=explain(full,[pair.scores.native,...compute(pair.a,pair.b)]).score;
      maxError=Math.max(maxError,Math.abs(p.scores.local-pair.scores.local),Math.abs(fitted-pair.scores.fitted));
      assert.ok(maxError<1e-12);
      checks++;
    }
    for(const arm of ["local","gap"]) for (const cap of [0,1]) {
      const first=pairs=>pairs.filter(p=>p.ranks[arm][cap]&&p.ranks[arm][cap]<=10)
          .sort((p,q)=>p.ranks[arm][cap]-q.ranks[arm][cap]).map(p=>p.id);
      assert.deepEqual(first(rebuilt.pairs),first(block.pairs));
      queues++;
    }
    blocks++;candidates+=index.size;
  }
  for (const curve of c.curves) {
    const matches=c.blocks.flatMap(b=>b.pairs.filter(p=>{
      const r=p.ranks[curve.arm][data.caps.indexOf(curve.cap)];
      return r && r<=curve.k;
    }));
    assert.equal(matches.length,curve.reviews);
    assert.equal(matches.filter(p=>p.truth).length,curve.hits);
  }
}
assert.equal(blocks,60);
assert.throws(()=>parseLog("bad\nnot a log"));
const example=read("research/atlas_events/budget.json");
for (let i=0;i<500;i++) {
  const point=example.points[i];
  assert.equal(point.k,i+1);
  for(const model of ["graph","history","broad"]) {
    const hits=example.tags.filter(t=>t[model]<=point.k);
    assert.equal(hits.length,point[model].hits);
    assert.equal(hits.filter(t=>t.covered).length,point[model].covered);
  }
}
console.log(JSON.stringify({blocks,candidates,checks,queues,maxError,eventBudgets:500},null,2));
