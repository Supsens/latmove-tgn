import assert from "node:assert/strict";
import {gunzipSync} from "node:zlib";
import {readFileSync} from "node:fs";
import {compareReference} from "./comparison.mjs";

const html=readFileSync(new URL("../../delivery/atlas/Tracepoint-Atlas.html",import.meta.url),"utf8");
const data=JSON.parse(gunzipSync(Buffer.from(html.split('id="payload">')[1].split("</script>")[0],"base64")));
let n=0,steps=0;
for(const {id:fixture,cells} of data.FAMILIES.fixtures){
  const groups=new Map();
  for(const event of cells.filter(r=>r.method==="graphsage")){
    const {seed,family}=event;
    for(const ref of event.references){
      for(const model of ["GraphSAGE","TGN","XGBoost"]){
        const graph=model==="GraphSAGE",fold=ref.edges[0].protocol;
        assert.ok(ref.edges.every(e=>e.protocol===fold&&e.logon==="Network"));
        const results=compareReference(graph?data.STATIC:data.WITHHELD,{fixture,seed,family},ref,model);
        for(const r of results){
          n++;steps+=r.steps.length;
          const id=[model,graph?"":fold,r.arm].join("/");
          if(!groups.has(id))groups.set(id,{refs:0,tp:0,detected:0,touched:0,exact:0});
          const g=groups.get(id);
          const hits=r.steps.filter(x=>x.alert).length;
          g.refs++;g.tp+=hits;g.detected+=+(hits>0);g.touched+=+(r.recovered.length>0);g.exact+=+r.exact;
          assert.ok(!r.exact||hits===ref.edges.length);
          if(graph&&r.arm==="first_directed"){
            assert.deepEqual(r.steps,ref.edges.map(({id,score,alert})=>({id,score,alert})));
          }
        }
      }
    }
  }
  for(const [key,g] of groups){
    const [model,fold,arm]=key.split("/");
    const stat=model==="GraphSAGE"?data.STATIC_MODELS.find(x=>x.fixture===fixture&&x.arm===arm):
      data.TYPES.find(x=>x.fixture===fixture&&x.arm===arm&&x.scope==="target"&&x.fold===fold&&x.model===model);
    assert.deepEqual(g,{refs:stat.references,tp:stat.tp,detected:stat.any_hit??stat.detected,touched:stat.touch??stat.touched,exact:stat.exact},key);
  }
}
assert.equal(n,7200);
console.log(n,"paired path decisions and",steps,"step reads matched the holdout tables.");
