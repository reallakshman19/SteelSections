import test from 'node:test';import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';
import {buildCivilHandover,civilHandoverCSV,civilSupportPlanSVG} from '../web/uxml/structural-civil.mjs';
const model=()=>JSON.parse(readFileSync(new URL('./fixtures/shear-frame-cantilever.json',import.meta.url),'utf8')).model;
const vector=(fy,mz)=>({Fx_kn:0,Fy_kn:fy,Fz_kn:0,Mx_knm:0,My_knm:0,Mz_knm:mz});
const bound=m=>({model:structuredClone(m),payload:{input_sha256:'identity-test',hashes:{canonical_sha256:'identity-test'},result:{analysis_method:'LINEAR TEST FIXTURE',frame_analysis_status:'PASS',combination_factors:{ULS:{C:{D:1}},SLS:{S:{D:1}}},equilibrium_by_combo:{C:{status:'PASS'},S:{status:'PASS'}},reactions:{A:{action_basis:'support_on_structure',ULS:vector(900,999),SLS:vector(900,999),ULS_combos:{C:vector(10,20)},SLS_combos:{S:vector(5,10)},envelope_is_concurrent:false}}}}});
test('reverses actual concurrent six action vector, not independent envelope extrema',()=>{
 let m=model(),r=buildCivilHandover(m,bound(m));assert.equal(r.cases.length,2);assert.equal(r.cases[0].structureOnSupport.Fy_kn,-10);assert.equal(r.cases[0].structureOnSupport.Mz_knm,-20);assert.equal(r.cases[1].structureOnSupport.Fy_kn,-5);assert.equal(r.cases[1].comboId,'S');assert.equal(r.cases[0].status,'REPORTED_CONCURRENT');assert.match(civilHandoverCSV(r),/"structure_on_support","0","-10","0","0","0","-20"/);
});
test('stale solved model and missing vector yield no fabricated current values',()=>{
 const m=model(),b=bound(m);m.grade='S355';assert.equal(buildCivilHandover(m,b).cases.length,0);assert.equal(buildCivilHandover(m,b).status,'GEOMETRY_ONLY_NOT_RUN_OR_STALE');
 const c=bound(m);delete c.payload.result.reactions.A.ULS_combos.C.Mz_knm;assert.equal(buildCivilHandover(m,c).cases.length,1);c.payload.result.equilibrium_by_combo.S.status='FAIL';assert.equal(buildCivilHandover(m,c).cases[0].status,'REVIEW_DIAGNOSTIC');
});
test('explicit support and known pad geometry only, no assumed footprint',()=>{
 const m=model(),q=buildCivilHandover(m);assert.equal(q.supports.length,1);assert.equal(q.cases.length,0);assert.equal(q.supports[0].baseDesignStatus,'NOT_EVALUATED');assert.match(civilSupportPlanSVG(q),/DRAFT \/ NO FOUNDATION APPROVAL/);
});

test("identical reactions cannot hide unresolved load basis or failed frame in loose civil CSV",()=>{
 const m=model(),a=bound(m),b=bound(m);b.payload.result.load_case_coverage={omitted_from_all:["L"],policy:"LEGACY_GENERATED_POLICY",design_basis_status:"HOLD_INCOMPLETE_ACTION_COVERAGE"};
 const r=buildCivilHandover(m,b);assert.deepEqual(r.cases.map(x=>x.structureOnSupport),buildCivilHandover(m,a).cases.map(x=>x.structureOnSupport));assert(r.cases.every(x=>x.reuseDisposition==="DIAGNOSTIC_ONLY_LOAD_BASIS_UNQUALIFIED"));assert.match(civilHandoverCSV(r),/HOLD_INCOMPLETE_ACTION_COVERAGE/);
 b.payload.result.frame_analysis_status="FAIL";assert(buildCivilHandover(m,b).cases.every(x=>x.reuseDisposition==="DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS"));
});
test("coupled study retains rigid frame vectors but marks civil export diagnostic",()=>{const m=model(),b=bound(m);b.payload.result.coupled_sleeper_studies={SL:{status:"REVIEW_ONLY"}};const r=buildCivilHandover(m,b);assert.equal(r.resultBasis,"RIGID_REFERENCE_ONLY_COUPLED_STUDY");assert(r.cases.every(c=>c.status==="REVIEW_DIAGNOSTIC"&&c.reuseDisposition==="DIAGNOSTIC_ONLY_RIGID_REFERENCE_COUPLED_STUDY"));assert.equal(r.cases[0].structureOnSupport.Fy_kn,-10);});
