import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFileSync} from "node:fs";
import {buildInventory,rankLinks,readQueue} from "./linkage.mjs";

const logTable=JSON.parse(readFileSync(new URL("./log1p.json",import.meta.url)));
assert.equal(logTable.length,1801);
logTable.forEach((v,i)=>assert.ok(Math.abs(v-Math.log1p(i))<2e-15));
const root=new URL("../../research/atlas_decoder/results/",import.meta.url);
const read=k=>readFileSync(new URL(k,root));
const ledger=JSON.parse(gunzipSync(read("ledger.json.gz")));
const {fixtures}=JSON.parse(read("view.json"));
const [fields,...data]=read("queues.csv").toString().trim().split(/\r?\n/);
const rows=data.map(row=>Object.fromEntries(row.split(",").map((v,i)=>[fields.split(",")[i],v])));
let orders=0,caseRanks=0,checks=0;
for(const [name,{events,runs}] of Object.entries(fixtures)){
  const sources=Object.fromEntries(Object.entries(events).reverse().map(([k,{pathId,step,...e}])=>[k,e]));
  const inventory=await buildInventory(sources,false,logTable);
  assert.equal(new Set(inventory.map(p=>p.digest)).size,inventory.length);
  for(const [seed,run] of Object.entries(runs)){
    const fit=ledger[name].fits[seed];
    run.models=fit.models;
    assert.equal(inventory.length,run.candidates);
    for(const method of Object.keys(run.queues)){
      const ranked=rankLinks(inventory,run,method);
      const digest=createHash("sha256").update(JSON.stringify(ranked.map(r=>r.path.steps))).digest("hex");
      const key=[name,seed,method].join("/");
      assert.deepEqual(ranked.slice(0,20).map(p=>p.path.steps),run.queues[method],key);
      assert.equal(digest,fit.orders[method],key);
      orders++;
      const byKey=new Map(ranked.map(r=>[r.path.key,r]));
      for(const ref of run.references){
        const r=byKey.get(ref.events.join("/"));
        assert.equal(r.rank,ref.ranks[method]);
        if(method==="linkage_tgn"){
          assert.ok(Math.abs(r.value-ref.margin)<1e-10);
          for(const k of Object.keys(ref.contributions)){
            assert.ok(Math.abs(r.contributions[k]-ref.contributions[k])<1e-10);
          }
        }
        caseRanks++;
      }
      for(const scope of ["all","short"]){
        const expected=rows.find(r=>r.fixture===name&&r.seed===seed&&r.method===method&&r.scope===scope);
        const chosen=scope==="all"?ranked:rankLinks(inventory,run,method,true);
        const a=readQueue(chosen,run), b=readQueue(chosen,run,80,true);
        assert.equal(chosen.length,+expected.candidates);
        assert.equal(a.exact,+expected.exact);
        assert.equal(a.positions,+expected.positions);
        assert.equal(b.exact,+expected.exact80);
        assert.equal(b.positions,+expected.positions80);
        assert.equal(b.queue.length,+expected.reviewed80);
        checks++;
      }
    }
  }
}
const edge=(time,from,to)=>({time,from,to,protocol:"Negotiate",logon:"Network",success:true});
const tiny={a:edge(10,"a","b"),b:edge(10,"b","c"),c:edge(1810,"b","c"),d:edge(1811,"b","d"),e:edge(1821,"c","a"),f:edge(1811,"c","c")};
const test=await buildInventory(tiny,true);
assert.deepEqual(test.map(p=>p.key).sort(),["a/c","c/e"]);
assert.ok(test.every(p=>p.features.same_account===0));
console.log("Verified",orders,"complete orders,",caseRanks,"case ranks and",checks,"queue comparisons.");
