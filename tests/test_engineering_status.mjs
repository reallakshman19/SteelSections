import test from "node:test";
import assert from "node:assert/strict";
import {deflectionReceipt,equilibriumReceipt,equilibriumStatusText,aggregateEngineeringStatus} from "../web/engineering-status.mjs";
import {resultCoverage} from "../web/workbench-results-explorer.mjs";
import {studyCoverage,studySummary} from "../web/workbench-study-panel.mjs";
import {memberHeatDatum,scopedMemberHeatDatum} from "../web/workbench-utilization-overlay.mjs";

test("tri-state deflection: old true+incomplete is never PASS; no report is not FAIL",()=>{
  assert.equal(deflectionReceipt({defl_ok:true,deflection_peak:{coverage:"DISCRETE_MESH_REVIEW"}}).status,"REVIEW");
  assert.equal(deflectionReceipt({defl_ok:false,deflection_peak:{coverage:"DISCRETE_MESH_REVIEW"}}).status,"FAIL");
  assert.equal(deflectionReceipt({}).status,"NOT_EVALUATED");
  assert.equal(resultCoverage({defl_ok:null,deflection_peak:{coverage:"NODAL_ONLY_FOR_RELEASED_MEMBERS"}}).deflection,"REVIEW");
});
test("independent equilibrium mixed case order, incomplete not failure, diagnostic residual not max",()=>{
  let r={equilibrium_by_combo:{U1:{status:"NOT_EVALUATED",force_status:"PASS",moment_status:"NOT_EVALUATED",force_norm_kn:.00001,moment_norm_knm:99},U2:{status:"PASS",force_norm_kn:.000001,moment_norm_knm:.000001}}};
  let v=equilibriumReceipt(r);assert.equal(v.status,"NOT_EVALUATED");assert.equal(v.max_evaluated_moment_norm_knm,.000001);
  assert.match(equilibriumStatusText(r),/NOT_EVALUATED.*0 FAIL.*1 incomplete/);
  r.equilibrium_by_combo.U3={status:"FAIL",force_status:"FAIL",moment_status:"NOT_EVALUATED",force_norm_kn:.1,moment_norm_knm:100};
  v=equilibriumReceipt(r);assert.equal(v.status,"FAIL");assert.equal(v.counts.FAIL,1);assert.equal(v.max_evaluated_moment_norm_knm,.000001);
  assert.equal(aggregateEngineeringStatus(["NOT_EVALUATED","FAIL","PASS"]),"FAIL");
  assert.equal(equilibriumReceipt({}).status,"NOT_EVALUATED");
});
test("study and heatmap withhold unverified pass and preserve known diagnostic failure",()=>{
  const c={"Status":"NOT_EVALUATED","Gov. UR":null,"Diagnostic Gov. UR":.4,"Gov. Combo":"U",demand_integrity_status:"PHYSICAL_EQUILIBRIUM_NOT_EVALUATED","Shear UR":.3};
  const r={steel_design:{code_basis:"AISC360_ASCE7_ACI318",members:{M:{...c,case_checks:{U:c}}}},combination_factors:{ULS:{U:{}}}};
  assert.equal(memberHeatDatum(r,"M").ratio,null);
  assert.equal(scopedMemberHeatDatum(r,"M",{combo:"U",metric:"shear"}).ratio,null);
  const s={status:"SOLVED",summary:{frame:"REVIEW",steel:"REVIEW",components:"REVIEW",equilibrium:"PASS",deflection:"REVIEW",deflectionCoverageComplete:false},localReceipt:{x:{status:"PASS"}}};
  assert.equal(studyCoverage(s).rank,1);
  assert.equal(studyCoverage({...s,summary:{...s.summary,equilibrium:"FAIL"}}).rank,2);
});
