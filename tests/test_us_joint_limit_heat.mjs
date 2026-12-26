import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {componentHeatData,componentScopeOptions} from "../web/workbench-component-heat.mjs";
import {currentClauseEntity} from "../web/workbench-results-explorer.mjs";
import {clauseSelectionIndex,clauseSelection} from "../web/workbench-clause-explorer.mjs";
test("actual signed member-end connection source receipts select exact heat point and inputs",()=>{
 const models=JSON.parse(execFileSync("python",["-c",`import json
from pathlib import Path
from core.solve_api import solve_json
names=("US_J2_longitudinal_fillet","US_J3_single_bearing_bolt","R22_eccentric_bolt","R22_eccentric_weld")
print(json.dumps([(raw,json.loads(solve_json(json.dumps(raw)))) for raw in [json.loads(Path("data/examples/"+n+".json").read_text()) for n in names]]))
`],{encoding:"utf8",maxBuffer:8*1024*1024}));
 for(const [model,solved] of models){
  const result=solved.result,registry=solved.clause_registry,checks=registry.receipts.filter(x=>x.entity_kind==="member_end");
  assert.equal(checks.length,model.project_id==="R22_eccentric_bolt"?3:model.project_id==="R22_eccentric_weld"?1:2);
  for(const r of checks){
   const metric="clause:"+r.check_id,opts=componentScopeOptions(model,result,"joints",metric);assert(opts.metrics.some(x=>x[0]===metric));
   const rows=componentHeatData(model,result,"joints",{combo:"G2-ULS",metric,registry});
   const label=rows.find(x=>x.id==="M2 / i"),other=rows.find(x=>x.id==="M / j");
   assert.equal(label.receiptId,r.receipt_id);assert.equal(label.entityId,r.entity_id);assert.equal(label.ratio,r.utilization);assert.equal(label.status,r.conservative_screen_ur!=null?"NOT_EVALUATED":r.status);if(r.conservative_screen_ur!=null)assert.equal(label.label,"BOUND · N/E");
   assert.equal(other.ratio,null);assert.equal(other.status,"NOT_EVALUATED");
   const index=clauseSelectionIndex(registry),linked=clauseSelection(index,{kind:"receipt",id:label.receiptId});
   assert(linked.inputIds.size>1);assert(linked.receiptIds.has(r.receipt_id));
   const state={},focus={entityKind:"member_end",selectId:"M2",memberId:label.entityId,receiptId:label.receiptId};
   const expected={entityId:r.entity_id,entityKind:"member_end"};
   assert.deepEqual(currentClauseEntity(state,"M2","members",focus),expected);
   // Real UI consumes focus then calls renderer again. Scope must persist.
   assert.deepEqual(currentClauseEntity(state,"M2","members",null),expected);
   assert.deepEqual(currentClauseEntity(state,"M2","members",null),expected);
   assert.deepEqual(currentClauseEntity(state,"M","members",null),{entityId:"M",entityKind:"members"});
  }
 }
});
