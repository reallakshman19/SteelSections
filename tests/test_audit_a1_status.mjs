import test from "node:test";
import assert from "node:assert/strict";
import {resultCoverage, utilizationFor} from "../web/workbench-results-explorer.mjs";
import {memberHeatDatum} from "../web/workbench-utilization-overlay.mjs";

test("explicit engineering status is authoritative even if old boolean disagrees",()=>{
  assert.equal(resultCoverage({deflection_status:"REVIEW",defl_ok:null}).deflection,"REVIEW");
  assert.equal(resultCoverage({deflection_status:"FAIL",defl_ok:true}).deflection,"FAIL");
  assert.equal(resultCoverage({deflection_status:"NOT_EVALUATED",defl_ok:null}).deflection,"NOT_EVALUATED");
});
test("unverified physical equilibrium does not expose assessed UR",()=>{
 const r={steel_design:{members:{M:{Status:"NOT_EVALUATED","Gov. UR":.3,"Gov. Combo":"U",demand_integrity_status:"PHYSICAL_EQUILIBRIUM_NOT_EVALUATED"}}}};
 assert.equal(utilizationFor(r,"M").ur,null);
 assert.equal(memberHeatDatum(r,"M").ratio,null);
});
