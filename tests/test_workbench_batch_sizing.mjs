import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {planMemberSplit} from "../web/workbench-canvas-geometry.mjs";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {planBatchSizing,finishSizingCandidate,applySizingCandidate,selectedSpans,sizingOptions,sizingReceipt} from "../web/workbench-batch-sizing.mjs";
const load=p=>JSON.parse(readFileSync(new URL(p,import.meta.url)));
const cat=parseSectionCatalogue(readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8"));
const rack=()=>load("../data/examples/T1_2Tier_Rack_BS5950.json");
const fixture=()=>load("./fixtures/shear-frame-cantilever.json").model;
const plan=(model,memberIds,alternatives)=>planBatchSizing(model,{memberIds,alternatives,sectionRows:cat,targetUr:.75,revision:3});
function raw(model,status="PASS"){
 const sha="0".repeat(64),members=Object.fromEntries(model.members.map(m=>[m.id,{"Gov. UR":.6,Status:status,"Gov. Combo":"C"}]));
 return {input_sha256:sha,hashes:{canonical_sha256:sha},result:{frame_analysis_status:"PASS",steel_design:{status,members,max_ur:.6},component_design:{status:"NOT_EVALUATED"},equilibrium_by_combo:{C:{status:"PASS",force_residual_kn:[0,0,0],moment_residual_knm:[0,0,0],force_norm_kn:0,moment_norm_knm:0}},combination_factors:{ULS:{C:{D:1}}},max_defl_mm:1,defl_limit_mm:10,defl_ok:true,load_case_coverage:{status:"REVIEW",design_basis_status:"HOLD_LEGACY_FACTORS_NOT_CODE_QUALIFIED"}}};
}
test("rack exact section alternatives are isolated, retain signed loads releases array/overrides and baseline",()=>{
 const m=rack(),before=structuredClone(m),ids=m.members.filter(x=>x.section==="UB 254x146x31"&&x.id.includes("_S2__")).slice(0,2).map(m=>m.id),p=plan(m,ids,["UB 254x146x37","UB 254x146x43"]);
 assert.equal(p.rows.length,3);assert.deepEqual(m,before);assert.deepEqual(p.rows[0].model,m);
 for(const r of p.rows.slice(1)){assert.equal(r.status,"QUEUED",r.error);for(const key of ["interface_loads","member_line_loads","load_combinations","supports","joint_ports","array_defs","foundations","sleepers","analysis"])assert.deepEqual(r.model[key],m[key],key);
  for(const member of r.model.members){const old=m.members.find(x=>x.id===member.id);assert.deepEqual(member.releases_i,old.releases_i);assert.deepEqual(member.releases_j,old.releases_j);assert.equal(member.pinned,old.pinned);assert.equal(member.section,p.memberIds.includes(member.id)?r.alternative:old.section);}
  assert.equal(r.model.array_instances.length,m.array_instances.length);
  assert.ok(r.model.array_instances.some(x=>Object.keys(x.override_ownership??{}).some(id=>p.memberIds.includes(id))));
 }
});
test("expands physical span and rejects unqualified custom, duplicate, unauthorized or excessive alternatives",()=>{
 const m=fixture(),id=m.members[0].id;const p=plan(m,[id],["UB 152x89x16"]);
 assert.equal(p.rows[1].status,"QUEUED",p.rows[1].error);
 assert.deepEqual(selectedSpans(m,[id]),[m.members[0].physical_span_id||id]);
 assert.throws(()=>plan(m,[id],["MISSING"]),/unavailable/);
 assert.throws(()=>plan(m,[id],["UB 152x89x16","UB 152x89x16"]),/distinct/);
 assert.throws(()=>plan(m,["missing"],["UB 152x89x16"]),/exact model/);
 assert.throws(()=>planBatchSizing(m,{memberIds:[id],alternatives:["UB 152x89x16"],targetUr:0,sectionRows:cat}),/target UR/);
 assert.equal(sizingOptions(m,[{...cat[0],custom:true}]).length,0);
});
test("exact native scope retains signed balance, holds code/connection coverage and refuses stale apply",()=>{
 const m=fixture(),p=plan(m,[m.members[0].id],["UB 152x89x16"]),r=p.rows[1];r.status="RUNNING";
 finishSizingCandidate(p,r,cat,raw(r.model));assert.equal(r.status,"SOLVED");assert.equal(r.receipt.status,"DIAGNOSTIC_INCOMPLETE");assert.deepEqual(r.receipt.signedEquilibriumByCombo.C.force_residual_kn,[0,0,0]);
 assert.equal(r.receipt.targetScreen,"WITHIN_TARGET_NUMERIC_ONLY");
 const next=applySizingCandidate(p,r.id,{model:m,revision:3,sectionRows:cat});assert.notEqual(next,m);assert.equal(next.members[0].section,r.alternative);
 assert.throws(()=>applySizingCandidate(p,r.id,{model:m,revision:4,sectionRows:cat}),/stale/);
 assert.throws(()=>applySizingCandidate(p,r.id,{model:m,revision:3,sectionRows:cat.slice(1)}),/stale/);
 assert.throws(()=>applySizingCandidate(p,"Baseline",{model:m,revision:3,sectionRows:cat}),/solved variant/);
 assert.deepEqual(sizingReceipt(p).snapshot,m);
});
test("failed/native malformed result does not become a qualified success",()=>{
 const m=fixture(),p=plan(m,[m.members[0].id],["UB 152x89x16"]),r=p.rows[1];r.status="RUNNING";
 assert.throws(()=>finishSizingCandidate(p,r,cat,{...raw(r.model),input_sha256:"false"}),/Exact native/);
 finishSizingCandidate(p,r,cat,raw(r.model,"FAIL"));assert.equal(r.receipt.status,"FAILED_SCREEN");
});
test("current physical connection declaration is held before solving resized candidate",()=>{
 const m=rack(),beam=m.members.find(x=>x.id==="RACK1_S2__BEAM_T1");
 m.design_opts.joint_connection_checks=[{member_id:beam.id,end:"i",port_id:beam.ni_port,resistance_reference:"Declared retained source"}];
 const p=plan(m,[beam.id],["UB 254x146x37"]),r=p.rows[1];assert.equal(r.status,"QUEUED",r.error);
 assert.equal(m.design_opts.joint_connection_checks[0].reconfirm_required,undefined);
 assert.equal(r.model.design_opts.joint_connection_checks[0].reconfirm_required,true);
 assert.equal(r.model.design_opts.joint_connection_checks[0].resistance_reference,"Declared retained source");
});

test("all split pieces of a selected physical span are resized together",()=>{
 const m=fixture(),id=m.members[0].id,split=planMemberSplit(m,{memberId:id,mode:"midspan"}).model;
 const p=plan(split,[split.members[0].id],["UB 152x89x16"]),row=p.rows[1];
 assert.equal(row.status,"QUEUED",row.error);assert.equal(p.memberIds.length,2);
 assert.ok(row.model.members.every(x=>x.section==="UB 152x89x16"));
 assert.deepEqual(row.model.interface_loads,split.interface_loads);
});
