import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {gunzipSync} from "node:zlib";
import {readFileSync} from "node:fs";
import {readFuture,futureMethods} from "./futures.mjs";
import {buildInventory,rankLinks,readQueue} from "./linkage.mjs";

const input=path=>readFileSync(new URL("../../"+path,import.meta.url));
const html=input("delivery/atlas/Tracepoint-Atlas.html").toString();
const body=html.split('id="payload">')[1].split("</script>")[0];
const {FUTURES,REPEATS,LOGS,PAIRED}=JSON.parse(gunzipSync(Buffer.from(body,"base64")));
const {draws}=JSON.parse(gunzipSync(input("research/atlas_replication/results/ledger.json.gz")));
const digest=rows=>createHash("sha256").update(JSON.stringify(rows)).digest("hex");
let orders=0,reads=0,events=0;
for(const fixture of ["v1","v2"]){
  const streams=FUTURES[fixture];
  assert.equal(streams.draws.length,50);
  for(const ref of draws[fixture]){
    const draw=ref.draw;
    for(const density of ["full","sparse"]){
      const frame=readFuture(streams,draw,density);
      assert.equal(frame.sha256,ref.csv_sha256);
      assert.equal(Object.keys(frame.events).length,ref[density].events);
      assert.equal(digest(Object.keys(frame.events).map(Number)),ref[density].ids);
      events+=Object.keys(frame.events).length;
      const inventory=await buildInventory(frame.events,false,LOGS);
      assert.equal(inventory.length,ref[density].candidates);
      for(const [s,run] of Object.entries(frame.runs)){
        const row=REPEATS.find(r=>r.fixture===fixture&&r.draw===draw&&r.density===density&&r.seed===+s);
        assert.equal(row.references,run.references.length);
        assert.equal(Object.values(run.scores).filter(v=>run.inclusive?v>=run.threshold:v>run.threshold).length,row.alerts);
        for(const method of futureMethods){
          const ranked=rankLinks(inventory,run,method);
          const key=[fixture,draw,density,s,method].join("/");
          assert.equal(digest(ranked.map(p=>p.path.steps)),ref[density].seeds[s].orders[method],key);
          orders++;
          for(const budget of [20,80]){
            const result=readQueue(ranked,run,budget,budget===80);
            assert.equal(result.exact,row[method+"_hits"+budget],key);
            assert.equal(result.queue.length,row[method+"_reviews"+budget],key);
            assert.equal(result.positions,row[method+"_steps"+budget],key);
            reads++;
          }
        }
      }
    }
  }
}
for(const {fixture,density,budget,left,right,delta,wins,ties,losses} of PAIRED){
  const rows=REPEATS.filter(r=>r.fixture===fixture&&r.density===density);
  const total=Array(50).fill(0);
  for(const r of rows)total[r.draw-1]+=r[left+"_hits"+budget]-r[right+"_hits"+budget];
  assert.equal(total.filter(x=>x>0).length,wins);
  assert.equal(total.filter(x=>x<0).length,losses);
  assert.equal(total.filter(x=>!x).length,ties);
  assert.equal(total.reduce((a,b)=>a+b,0)/150,delta);
}
assert.equal(orders,3000);assert.equal(reads,6000);
console.log(events,"event instances,",orders,"complete rank hashes and",reads,"review budgets verified.");
