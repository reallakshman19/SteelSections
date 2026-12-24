import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {componentHeatData,componentScopeOptions} from "../web/workbench-component-heat.mjs";
import {clauseSelectionIndex,clauseSelection} from "../web/workbench-clause-explorer.mjs";
test("actual isolated concrete bearing and interaction keep full baseplate unassessed and exact clause links",()=>{
 const values=JSON.parse(execFileSync("python",["-c",`import json
from pathlib import Path
from core.solve_api import solve_json
names=("US_ACI_square_bearing","US_ACI_anchor_interaction")
print(json.dumps([(raw,json.loads(solve_json(json.dumps(raw)))) for raw in [json.loads(Path("data/examples/"+n+".json").read_text()) for n in names]]))
`],{encoding:"utf8",maxBuffer:8*1024*1024}));
 for(const [model,data] of values){
  const result=data.result,registry=data.clause_registry,r=registry.receipts.find(x=>["US.ACI.BEARING","US.ACI.INTERACTION"].includes(x.check_id));
  assert(r);const metric="clause:"+r.check_id;assert(componentScopeOptions(model,result,"aci_breakout",metric).metrics.some(x=>x[0]===metric));
  const label=componentHeatData(model,result,"aci_breakout",{combo:"G2-ULS",metric,registry}).find(v=>v.id==="S");
  assert.equal(label.ratio,r.utilization);assert.equal(label.receiptId,r.receipt_id);assert.equal(label.status,r.status);
  const full=componentHeatData(model,result,"baseplates",{registry}).find(v=>v.id==="S");assert.equal(full.ratio,null);
  const selection=clauseSelection(clauseSelectionIndex(registry),{kind:"receipt",id:r.receipt_id});assert(selection.inputIds.size>=3);
 }
});
