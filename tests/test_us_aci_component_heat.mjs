import test from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {componentHeatData,componentScopeOptions} from "../web/workbench-component-heat.mjs";

function native(mode,overload=false){
 const py=`import sys,json
sys.path.insert(0,"tests")
from test_us_aci_group_binding import model,bind,run
raw=model(sys.argv[1],{"FX":-12} if sys.argv[2]=="1" else None)
bind(raw,sys.argv[1])
print(json.dumps({"model":raw,"envelope":run(raw)}))`;
 return JSON.parse(execFileSync("python",["-c",py,mode,overload?"1":"0"],{encoding:"utf8",maxBuffer:8*1024*1024,stdio:["ignore","pipe","ignore"]}));
}
test("actual ACI support clause heat uses source receipt, not combined baseplate ratio",()=>{
 for(const mode of ["TENSION","SHEAR"]){
  const {model,envelope}=native(mode);const r=envelope.result,registry=envelope.clause_registry;
  const receipt=registry.receipts.find(v=>v.check_id==="US.ACI."+mode&&v.entity_id==="S");
  const d=componentHeatData(model,r,"aci_breakout",{combo:"G2-ULS",metric:"clause:US.ACI."+mode,registry})[0];
  assert.equal(d.id,"S");assert.equal(d.kind,"supports");assert.equal(d.receiptId,receipt.receipt_id);assert.equal(d.ratio,receipt.utilization);assert.equal(d.status,"REVIEW");
  assert.equal(componentHeatData(model,r,"baseplates")[0].ratio,null);
  assert.equal(componentScopeOptions(model,r,"aci_breakout").combos[0],"G2-ULS");
  assert.equal(componentHeatData(model,r,"aci_breakout",{combo:"G2-ULS",metric:"clause:US.ACI."+mode})[0].ratio,null);
 }
});
test("actual ACI isolated failure cannot become a generic anchor or alternate-clause pass",()=>{
 const {model,envelope}=native("SHEAR",true),r=envelope.result,registry=envelope.clause_registry;
 const shear=componentHeatData(model,r,"aci_breakout",{combo:"G2-ULS",metric:"clause:US.ACI.SHEAR",registry})[0];
 assert.equal(shear.status,"FAIL");assert.ok(shear.ratio>1);assert.equal(shear.style,"u5");
 const tension=componentHeatData(model,r,"aci_breakout",{combo:"G2-ULS",metric:"clause:US.ACI.TENSION",registry})[0];
 assert.equal(tension.status,"NOT_EVALUATED");assert.equal(tension.ratio,null);assert.equal(tension.overallFailure,true);
 assert.equal(tension.otherFailureReceiptId,shear.receiptId);
 const aggregate=componentHeatData(model,r,"baseplates")[0];assert.equal(aggregate.ratio,null);assert.equal(aggregate.overallFailure,true);
 const missing=componentHeatData(model,r,"aci_breakout",{combo:"G2-ULS",metric:"clause:US.ACI.SHEAR"})[0];assert.equal(missing.ratio,null);assert.ok(missing.overallFailure);
});
