import {crossAge} from "./temporal.mjs";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
const read=f=>readFileSync(new URL("../../research/atlas_retention/mechanism/"+f,import.meta.url),"utf8");
const {targets,models}=JSON.parse(read("browser.json"));
const dir=new URL("../../research/atlas_joint/",import.meta.url);
const model=JSON.parse(readFileSync(new URL("joint.json",dir)));
const tags=model.cases.filter(c=>c.tagged).sort((a,b)=>Number(a.id)-Number(b.id));
assert.deepEqual(targets.map(t=>t.id),tags.map(c=>c.id));
for(const [seed,m] of Object.entries(models)){
  assert.equal(m.sha,createHash("sha256").update(readFileSync(new URL("results/auth-"+seed+".npz",dir))).digest("hex"));
}
const [header,...rows]=read("contrasts.csv").trim().split(/\r?\n/);
let count=0, err=0;
for(const row of rows){
  const r=Object.fromEntries(row.split(",").map((v,i)=>[header.split(",")[i],v]));
  const t=targets[+r.tag-1],m=models[r.seed];
  for(const [name,a,b] of [["full",false,false],["age_only",false,true],["other_only",true,false],["omit",true,true]]){
    const actual=crossAge(m,t,r.scope,a,b);
    const expected=+r["score_"+name];
    err=Math.max(err,Math.abs(actual-expected));
    assert.equal(actual>=m.threshold,expected>=m.threshold);
    count++;
  }
}
assert.ok(err<1e-6);
assert.equal(count,1800);
console.log(count,"four-way history probes verified. Maximum absolute error",err);
