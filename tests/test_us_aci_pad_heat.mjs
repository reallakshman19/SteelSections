import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {componentHeatData,componentScopeOptions} from "../web/workbench-component-heat.mjs";
test("actual ACI square pad exact named ULS and SLS source-linked overlays",()=>{
 const [model,data]=JSON.parse(execFileSync("python",["-c",`import json
from pathlib import Path
from core.solve_api import solve_json
raw=json.loads(Path("data/examples/US_ACI_square_pad.json").read_text())
print(json.dumps([raw,json.loads(solve_json(json.dumps(raw)))]))
`],{encoding:"utf8",maxBuffer:8*1024*1024}));
 const r=data.result,registry=data.clause_registry,rows=registry.receipts.filter(v=>v.entity_kind==="foundations");assert.equal(rows.length,6);
 for(const row of rows){
  const scope=row.check_id==="US.ACI.PAD.BEARING"?"footing_bearing":"footing_rc",metric="clause:"+row.check_id;
  const o=componentScopeOptions(model,r,scope,metric);assert(o.metrics.some(x=>x[0]===metric));assert(o.combos.includes(row.combo_id));
  const heat=componentHeatData(model,r,scope,{combo:row.combo_id,metric,registry}).find(v=>v.id==="F");
  assert.equal(heat.receiptId,row.receipt_id);assert.equal(heat.ratio,row.utilization);
 }
});
