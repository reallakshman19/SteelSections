import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {heatScopes,scopedMemberHeatDatum,memberHeatDatum} from "../web/workbench-utilization-overlay.mjs";
import {clauseSelectionIndex,clauseSelection,visibleClauseRows} from "../web/workbench-clause-explorer.mjs";
import {utilizationFor} from "../web/workbench-results-explorer.mjs";
test("actual paired physical equilibrium case reaches detached clause and governing view",()=>{
 const values=JSON.parse(execFileSync("python",["-c",`import sys,json
sys.path.insert(0,"tests")
from test_us_demand_integrity import paired_model
from core.solve_api import solve_json
print(json.dumps([json.loads(solve_json(json.dumps(paired_model(x)))) for x in (False,True)]))
`],{encoding:"utf8",maxBuffer:8*1024*1024}));
 for(const [index,data] of values.entries()){
  const result=data.result,registry=data.clause_registry,metric="clause:US.H1";
  assert(heatScopes(result,registry).metrics.some(x=>x[0]===metric));
  const good=scopedMemberHeatDatum(result,"M",{combo:"BALANCED",metric,registry});
  assert(Math.abs(good.ratio-.0025)<1e-10&&good.status==="REVIEW"&&good.receiptId);
  const bad=scopedMemberHeatDatum(result,"M",{combo:"UNBALANCED",metric,registry});
  assert.equal(bad.ratio,null);assert(bad.rawRatio>0&&bad.receiptId);
  assert.equal(bad.status,index?"FAIL":"NOT_EVALUATED");
  assert.equal(bad.label,index?"DIAG FAIL":"N/E diag");
  assert(bad.warning.includes("Physical equilibrium FAILED"));
  const idx=clauseSelectionIndex(registry),sel={kind:"receipt",id:bad.receiptId},linked=clauseSelection(idx,sel);
  const visible=visibleClauseRows(registry.receipts,linked,{includeUnresolved:false,relatedOnly:false,selection:sel});
  assert.equal(visible[0].receipt_id,bad.receiptId);
  assert(visible.some(x=>x.receipt_id===good.receiptId));
  const generic=scopedMemberHeatDatum(result,"M",{combo:"UNBALANCED",metric:"h1",registry});
  assert.equal(generic.ratio,null);assert(generic.rawRatio>0);
  assert.equal(memberHeatDatum(result,"M").ratio,null);
  assert.equal(utilizationFor(result,"M").ur,null);
 }
});
