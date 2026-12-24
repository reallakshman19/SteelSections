import {test} from "node:test";
import assert from "node:assert/strict";
import {componentRows,componentSourceIdentity,componentStatusCategory,buildComponentView,componentCaseGroup,componentCaption,componentLink} from "../web/workbench-component-overlay.mjs";
const model={members:[{id:"M1",ni_port:"A",nj_port:"B"},{id:"M2",ni_port:"B",nj_port:"C"}],joint_ports:[{id:"A",xyz_m:[0,2,0]},{id:"B",xyz_m:[1,2,0]},{id:"C",xyz_m:[2,2,0]}],supports:[{id:"P",port_id:"A",xyz_m:[0,2,0]},{id:"Q",port_id:"C",xyz_m:[2,2,0]}],foundations:[{id:"F",center_xz_m:[1,0],support_ids:["P","Q"],B_m:4,L_m:2,h_m:.5,pedestal_m:.5,pedestal_h_m:.4}],sleepers:[{id:"SL",p1_xyz_m:[0,0,1],p2_xyz_m:[2,0,1]}]};
const result={combination_factors:{ULS:{U1:{},U2:{}},SLS:{S1:{}}},component_design:{
 connections:{P:{status:"FAIL",screen_tier:"r",gov_ur:1.1,detail:{"Gov. Combo":"U1"},refined_by_combo:{U1:{status:"REVIEW",ur:null}},analytical_by_combo:{U1:{status:"PASS",ur:.2},U2:{status:"PASS",ur:.3}}}},
 foundations:{F:{status:"NOT_EVALUATED",structural_design:{Status:"NOT_EVALUATED"},cases:{S1:{state:"SLS",bearing:{status:"REVIEW",ur:.22,basis:"SLS allowable bearing"}},U1:{state:"ULS",bearing:{status:"PASS",ur:.1}}}}},
 sleepers:{SL:{status:"REVIEW",summary_urs:{rc_flexure_ur:.4,steel_ur:0,sliding_ur:null},cases:{S1:{status:"REVIEW",bearing_ur_sls:.2}}}},
 joint_connections:{checks:[{member_id:"M1",end:"j",port_id:"B",status:"REVIEW",plane:"x",offset_nuv_mm:[0,1,2],cases:{U1:{status:"REVIEW",ur:.7,face_actions:[-1,2,-3,0,5,-6]}}}]}
}};
test("baseplate governing and named case exact; missing refined is not silently substituted",()=>{
 const r=componentRows(model,result,{mode:"baseplate",metric:"governing"});assert.equal(r[0].value,1.1);assert.equal(r[0].caseId,"U1");assert.equal(componentStatusCategory(r[0]),"fail");assert.equal(r[1].value,null);
 const c=componentRows(model,result,{mode:"baseplate",metric:"case",caseId:"U1"})[0];assert.equal(c.value,null);assert.equal(c.tier,"refined reported case");
 assert.equal(componentRows(model,result,{mode:"baseplate",metric:"case",caseId:"U2"})[0].value,.3);
});
test("foundation and sleeper distinct reported terms, no invented overall UR",()=>{
 const f=componentRows(model,result,{mode:"foundation",metric:"status"})[0];assert.equal(f.value,null);assert.equal(f.structuralStatus,"NOT_EVALUATED");assert.deepEqual(f.anchor,[1,1.35,0]);
 const bearing=componentRows(model,result,{mode:"foundation",metric:"bearing",caseId:"S1"})[0];assert.equal(bearing.value,.22);assert.equal(bearing.overallStatus,"NOT_EVALUATED");assert.equal(bearing.status,"REVIEW");
 assert.equal(componentRows(model,result,{mode:"foundation",metric:"bearing",caseId:"U1"})[0].value,null);
 assert.equal(componentRows(model,result,{mode:"sleeper",metric:"status"})[0].value,null);assert.equal(componentRows(model,result,{mode:"sleeper",metric:"rc-flexure"})[0].value,.4);assert.equal(componentRows(model,result,{mode:"sleeper",metric:"steel"})[0].value,0);
 assert.equal(componentRows(model,result,{mode:"sleeper",metric:"sliding"})[0].value,null);
});
test("exact named joint face component, end identity, no configured/unconfigured false capacity",()=>{
 const both=componentRows(model,result,{mode:"joint-face",metric:"Fn",caseId:"U1"});assert.equal(both.length,2);assert.equal(both[0].id,"M1");assert.equal(both[0].end,"j");assert.equal(both[0].value,-1);assert.equal(both[1].status,"NOT_EVALUATED");assert.equal(both[1].value,null);assert.notEqual(componentSourceIdentity(both[0]),componentSourceIdentity(both[1]));
 assert.deepEqual(both[0].faceActions,[-1,2,-3,0,5,-6]);assert.deepEqual(both[0].offset_nuv_mm,[0,1,2]);
 assert.equal(componentRows(model,result,{mode:"joint-face",metric:"Mn",caseId:"U1"})[0].value,0);
 assert.equal(componentRows(model,result,{mode:"joint-status",metric:"case-ur",caseId:"U1"})[0].value,.7);
 const bad=structuredClone(result);bad.component_design.joint_connections.checks.push(bad.component_design.joint_connections.checks[0]);
 assert.equal(componentRows(model,bad,{mode:"joint-face",metric:"Fn",caseId:"U1"})[0].value,null);
});

test("component display keeps named scopes, missing and status independent from numbers",()=>{
 const f=buildComponentView(model,result,{mode:"foundation",metric:"bearing",caseId:"S1"}),r=f.rows[0];
 assert.equal(r.paintKey,"review");assert.equal(r.value,.22);assert.equal(r.overallStatus,"NOT_EVALUATED");
 assert.equal(componentCaseGroup("foundation","status"),null);assert.equal(componentCaseGroup("foundation","bearing"),"SLS");assert.equal(componentCaseGroup("baseplate","case"),"ULS");
 assert.equal(componentLink(r).target.sampleKey,componentSourceIdentity(r));assert.match(componentCaption(r),/0.22 UR/);
 const j=buildComponentView(model,result,{mode:"joint-face",metric:"Fn",caseId:"U1"});assert.equal(j.rows[0].paintKey,"negative3");assert.equal(j.rows[1].paintKey,"missing");
 assert.equal(j.byEntity.get("members\u0000M1")[0].end,"j");assert.equal(j.byKey.size,2);
 assert.equal(buildComponentView(model,result,{mode:"baseplate",metric:"governing"}).rows[0].paintKey,"fail");
});
