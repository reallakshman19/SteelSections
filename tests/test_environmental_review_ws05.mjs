import test from "node:test";
import assert from "node:assert/strict";
import {reviewFixture} from "./fixtures/environmental-review-ws05.mjs";
import {environmentalScenarios,stageReviewedEnvironmentalFactors,verifyCombinationReview,combinationReviewForCase} from "../web/environmental-combination-review.mjs";
import {environmentalResultReview} from "../web/environmental-results-review.mjs";
test("WS05 reviewed paired staging: explicit concurrent cases, no factor defaults and no model mutation",()=>{
 const c=reviewFixture(),staged=stageReviewedEnvironmentalFactors(c.original,c.args);
 assert.deepEqual(staged,c.plan);assert.equal(c.plan.rows.length,8);assert.equal(c.scenarios.length,2);
 assert.equal(verifyCombinationReview(c.model,c.plan.receipt).status,"REVIEWED_PROJECT_FACTORS");
 for(const [g,by] of Object.entries(c.model.load_combinations))for(const n of Object.keys(by))assert.equal(combinationReviewForCase(c.model,g,n).status,"REVIEWED_PROJECT_FACTORS");
 assert.throws(()=>stageReviewedEnvironmentalFactors(c.original,{...c.args,groupFactors:{ULS:{direct:1},SLS:{direct:1,external:1}}}),/explicit positive/);
 assert.throws(()=>stageReviewedEnvironmentalFactors(c.original,{...c.args,includeSteelWeight:true}),/steel self-weight/);
 const changed=structuredClone(c.model),n=Object.keys(changed.load_combinations.ULS)[0],caseName=Object.keys(changed.load_combinations.ULS[n])[0];changed.load_combinations.ULS[n][caseName]=1.5;
 assert.equal(verifyCombinationReview(changed,c.plan.receipt).status,"HOLD_STALE_OR_UNREVIEWED");
});
test("WS05 no overwrite, code intent HOLD and service/strength group discipline",()=>{
 const c=reviewFixture(),r=c.plan.rows[0];
 assert.throws(()=>stageReviewedEnvironmentalFactors(c.original,{...c.args,existingRows:[{...r,factor:2}]}),/differs/);
 const m=structuredClone(c.original);m.metadata.environmental_load_basis.profile_id="ASCE_7_22";m.metadata.environmental_load_basis.edition="ASCE/SEI 7-22";assert.throws(()=>environmentalScenarios(m),/HOLD/);
 const weighted=structuredClone(c.original);weighted.metadata.include_self_weight=true;
 const p=stageReviewedEnvironmentalFactors(weighted,{...c.args,includeSteelWeight:true,groupFactors:{ULS:{direct:1,external:1,steel_D:1.2},SLS:{direct:1,external:1,steel_D:1}}});
 assert.equal(p.rows.filter(l=>l.caseName==="D").length,4);
});
function resultFixture(c){
 const reactions={N0:{ULS_combos:{},SLS_combos:{}}},disps={},eq={},ends={};
 for(const [group,by] of Object.entries(c.model.load_combinations))for(const name of Object.keys(by)){
  reactions.N0[group+"_combos"][name]={Fx_kn:1,Fy_kn:2,Fz_kn:3,Mx_knm:4,My_knm:5,Mz_knm:6};
  disps[name]={N0:[.001,0,0,0,0,0],N1:[.004,0,.004,0,0,0]};eq[name]={status:"PASS"};ends[name]={M0:[1,2,3,4,5,6,0,0,0,0,0,0]};
 }
 return {environmental_assessment:{status:"SCREENING_ONLY"},combination_factors:c.model.load_combinations,support_nodes:["N0"],node_coords:{N0:[0,0,0],N1:[0,3,0]},reactions,equilibrium_by_combo:eq,node_displacements_all:disps,member_local_end_actions:ends,member_end_action_basis:"Local nodal member-end forces; member-on-node sign opposite; not cut actions.",steel_design:{code_basis:c.model.code_basis,members:{M0:{"Gov. Combo":Object.keys(c.model.load_combinations.ULS)[0],"Gov. UR":.7,Status:"REVIEW"}}}};
}
test("WS05 signed support moment reference, relative port drift and concurrent connection demand",()=>{
 const c=reviewFixture(),r=resultFixture(c),v=environmentalResultReview(c.model,r,{reference_xyz_m:[1,0,0],reference_label:"Explicit base datum",relativePorts:{base:"N0",top:"N1"},memberId:"M0",end:"i"});
 assert.equal(v.status,"PROJECT_INPUT_CONCURRENT_RESULT_REVIEW_ONLY");assert.equal(v.results.length,4);
 const q=v.results[0];assert.deepEqual(q.force_kN,[1,2,3]);assert.deepEqual(q.moment_about_reference_kNm,[4,8,4]);assert.equal(q.horizontal_base_shear_kN,Math.hypot(1,3));assert.equal(q.torsion_about_Y_kNm,8);
 assert.equal(q.relative_horizontal_drift.horizontal_ratio,Math.hypot(.003,.004)/3);assert.deepEqual(q.connection_demand.local_member_on_joint,[-1,-2,-3,-4,-5,-6]);assert.equal(q.member_utilization.value,.7);
 assert.equal(v.results.at(-1).member_utilization.status,"NOT_EVALUATED_FOR_THIS_COMBINATION");
 delete r.reactions.N0.ULS_combos[q.name];assert.equal(environmentalResultReview(c.model,r).status,"HOLD_INCOMPLETE_RESULT_COVERAGE");
});
