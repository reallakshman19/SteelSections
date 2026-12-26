import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {webcrypto} from "node:crypto";
import {stageReviewedBatch,assertReviewedBatch} from "../web/workbench-reviewed-batch.mjs";
import {makeSourceRecord,reviewSourceRecord,recordKey} from "../web/workbench-source-records.mjs";
globalThis.crypto??=webcrypto;
const original=()=>JSON.parse(fs.readFileSync(new URL("../data/examples/T1_2Tier_Rack_BS5950.json",import.meta.url)));
test("four explicit operations only touch exact members and retain all other engineering records",()=>{
  const m=original(),ids=m.members.filter(x=>!x.pinned).slice(1,4).map(x=>x.id);
  for(const op of ["rotate-90","rotate-minus-90","pin-both","fix-both"]){
    const s=stageReviewedBatch(m,ids,op);
    assert.deepEqual(s.ids,ids);assert.equal(s.changes.length,3);
    assert.equal(assertReviewedBatch(s,m,ids,op,true),s);
    for(const key of ["interface_loads","joint_ports","supports","load_combinations"])assert.deepEqual(s.plan.model[key],m[key]);
    for(let i=0;i<m.members.length;i++)if(!ids.includes(m.members[i].id))assert.deepEqual(s.plan.model.members[i],m.members[i]);
  }
});
test("review rejects stale model, changed selection, changed operation, pending JSON and invalid targets",()=>{
  const m=original(),ids=m.members.slice(0,2).map(x=>x.id),s=stageReviewedBatch(m,ids,"rotate-90");
  for(const [model,targets,op,edit] of [[structuredClone(m),ids,"rotate-90",true],[m,[ids[0]],"rotate-90",true],[m,ids,"pin-both",true],[m,ids,"rotate-90",false]])
    assert.throws(()=>assertReviewedBatch(s,model,targets,op,edit),/changed/);
  assert.throws(()=>stageReviewedBatch(m,[ids[0],"MISSING"],"pin-both"));
  assert.throws(()=>stageReviewedBatch(m,[ids[0],ids[0]],"rotate-90"));
  assert.throws(()=>stageReviewedBatch(m,ids,""));
});
test("source record records exact model and source digest and rejects corruption or target crossover",async()=>{
  const m=original(),target=m.members[0].id,tsv="target\t"+target+"\nsource\tTest explicit source\nD_FY\t-12";
  const record=await makeSourceRecord(m,"point",target,tsv,"Test explicit source");
  assert.equal(await reviewSourceRecord(record,m,"point",target),"current");
  const changed=structuredClone(m);changed.members[0].rotation_deg=90;
  assert.equal(await reviewSourceRecord(record,changed,"point",target),"stale");
  assert.notEqual(recordKey(m,"point",target),recordKey(m,"line",target));
  await assert.rejects(reviewSourceRecord({...record,tsv:tsv+"5"},m,"point",target));
  await assert.rejects(reviewSourceRecord(record,m,"point",m.members[1].id));
  await assert.rejects(reviewSourceRecord(record,{...m,project_id:"other"},"point",target));
});
