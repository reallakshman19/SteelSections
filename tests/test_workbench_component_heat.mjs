import test from "node:test";
import assert from "node:assert/strict";
import {componentHeatData,componentScopeOptions} from "../web/workbench-component-heat.mjs";
import fs from "node:fs";
const model={code_basis:"TEST",supports:[{id:"S",port_id:"P0",xyz_m:[0,0,0]},{id:"Z",port_id:"P9",xyz_m:[9,0,0]}],
 foundations:[{id:"F"}],sleepers:[{id:"SL"}],members:[{id:"M1",ni_port:"P0",nj_port:"P1",xi_m:0,yi_m:0,zi_m:0,xj_m:1,yj_m:0,zj_m:0},{id:"M2",ni_port:"P1",nj_port:"P2",xi_m:1,yi_m:0,zi_m:0,xj_m:2,yj_m:0,zj_m:0}]};
const result={combination_factors:{ULS:{U1:{D:1},U2:{D:2}},SLS:{S1:{D:1},S2:{D:.5}}},component_design:{connections:{S:{status:"FAIL",gov_ur:1.2,detail:{"Gov. Combo":"U1"}}},
 foundations:{F:{status:"NOT_EVALUATED",structural_design:{status:"NOT_EVALUATED","Flexure UR":1,coverage_gaps:["Bottom reinforcement not supplied"]},cases:{S1:{state:"SLS",bearing:{status:"REVIEW",ur:.2}},S2:{state:"SLS",bearing:{status:"NOT_EVALUATED",ur:null}},U1:{state:"ULS",bearing:{status:"NOT_EVALUATED",ur:null}}}}},
 sleepers:{SL:{status:"NOT_EVALUATED",summary_urs:{steel_ur:.2},cases:{U1:{state:"ULS",rc_check:{status:"NOT_EVALUATED",flexure_ur:.4}},S1:{state:"SLS",bearing_ur_sls:.3,sliding_ur:.2,sliding_status:"REVIEW"}}}},
 joint_connections:{checks:[{member_id:"M1",end:"j",status:"FAIL",cases:{U1:{status:"FAIL",ur:1.3},U2:{status:"NOT_EVALUATED",ur:null}}}]}}};
test("source boundary: unsupported foundation flexure not falsely green; SLS only",()=>{
 const d=componentHeatData(model,result,"footing_rc",{metric:"flexure"})[0];assert.equal(d.ratio,null);assert.equal(d.style,"missing");
 const b=componentHeatData(model,result,"footing_bearing",{metric:"bearing"})[0];assert.equal(b.ratio,.2);assert.equal(b.lowerBound,true);assert.equal(b.combo,"S1");
 assert.equal(componentHeatData(model,result,"footing_bearing",{metric:"bearing",combo:"U1"})[0].ratio,null);
 assert.deepEqual(componentScopeOptions(model,result,"footing_bearing","bearing").combos,["S1","S2"]);
});
test("connection and sleeper scoped statuses, explicit missing no shadow source",()=>{
 const bp=componentHeatData(model,result,"baseplates");assert.equal(bp[0].ratio,1.2);assert.equal(bp[0].style,"u5");assert.equal(bp[1].style,"missing");
 const joints=componentHeatData(model,result,"joints");assert.equal(joints.length,2);assert.equal(joints[0].id,"M1 / j");assert.equal(joints[0].ratio,1.3);assert.equal(joints[0].lowerBound,true);assert.equal(joints[1].ratio,null);
 const s=componentHeatData(model,result,"sleepers",{metric:"steel"})[0];assert.equal(s.ratio,null);
 const rc=componentHeatData(model,result,"sleepers",{metric:"rc_flexure"})[0];assert.equal(rc.ratio,.4);assert.equal(rc.lowerBound,true);
 const bearing=componentHeatData(model,result,"sleepers",{metric:"bearing"})[0];assert.equal(bearing.ratio,.3);assert.equal(bearing.combo,"S1");assert.equal(bearing.lowerBound,true);
});

test("overall footing failure does not fabricate failure in selected missing or low metric",()=>{
 const changed=structuredClone(result);changed.component_design.foundations.F.structural_design={status:"FAIL","Flexure UR":.2,"Shear UR":1.31,"Punching UR":null};
 const get=metric=>componentHeatData(model,changed,"footing_rc",{metric})[0];
 assert.equal(get("flexure").ratio,.2);assert.equal(get("flexure").status,"REVIEW");assert.equal(get("flexure").overallFailure,true);assert.equal(get("flexure").style,"u0-review");
 assert.equal(get("punching").label,"N/E !");assert.equal(get("punching").status,"NOT_EVALUATED");assert.equal(get("punching").overallFailure,true);
 assert.equal(get("shear").status,"FAIL");assert.equal(get("shear").ratio,1.31);assert.equal(get("shear").style,"u5");
});
