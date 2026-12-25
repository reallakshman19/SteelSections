import test from "node:test";
import assert from "node:assert/strict";
import {enumerateStudyVariants,studySummary,studyRowLocalReceipt} from "../web/workbench-study-panel.mjs";
test("explicit 3 by 3 H/L with selected exact role alternative yields 18 deterministic variants",()=>{
 const rows=enumerateStudyVariants({H_mm:"400,500,600",L_mm:"800,1000,1200"},"beam",["UB 203x133x25"]);
 assert.equal(rows.length,18);
 assert.deepEqual(rows[0],{id:"Study-1",H_mm:400,L_mm:800});
 assert.deepEqual(rows[1],{id:"Study-2",H_mm:400,L_mm:800,sections:{beam:"UB 203x133x25"}});
 assert.equal(new Set(rows.map(x=>x.id)).size,18);
});
test("no duplicate variants and bad, negative, blank, unbounded values rejected",()=>{
 assert.equal(enumerateStudyVariants({H_mm:"400,400, 500"}).length,2);
 for(const value of ["","400,","-1","NaN","Infinity","0"])assert.throws(()=>enumerateStudyVariants({H_mm:value}),/positive finite/);
 assert.throws(()=>enumerateStudyVariants({H_mm:"1,2,3,4,5",L_mm:"1,2,3,4,5"}),/exceeds/);
});
test("study summary distinguishes frame and component and missing equilibrium/mass",()=>{
 const m={joint_ports:[{id:"A",xyz_m:[0,0,0]},{id:"B",xyz_m:[3,4,0]}],members:[{id:"M",ni_port:"A",nj_port:"B",section:"a",xi_m:0,yi_m:0,zi_m:0,xj_m:3,yj_m:4,zj_m:0}]};
 const r=studySummary({result:{frame_analysis_status:"FAIL",component_design:{status:"REVIEW"},steel_design:{status:"PASS",max_ur:.8},max_defl_mm:12,defl_limit_mm:10,equilibrium_by_combo:{U1:{status:"PASS"}}}},m,[{name:"a",mass_kg_m:10}]);
 assert.deepEqual(r,{frame:"FAIL",components:"REVIEW",steel:"PASS",maxUr:.8,maxDefl:12,deflLimit:10,equilibrium:"PASS",eqCount:1,deflection:"FAIL",deflectionCoverageComplete:true,mass:50});
 assert.equal(studySummary({},m,[]).mass,null);
 assert.equal(studySummary({},m,[]).equilibrium,"NOT_EVALUATED");
});

test("held rows keep manual criteria inputs but neither calculate nor export local receipts",()=>{
 const shape={id:"TEST",parameters:[{id:"L_mm"}],sectionRoles:[],hosts:[],members:[]};
 const snapshot={shape_dimension:{dimension:"L_mm",direction:"maximum",limit_mm:2000,source:"Illustrative limit"},plate_strip:{strip_width_mm:100,strip_lever_mm:50,strip_thickness_mm:10,strip_force_kn:1,strip_allowable_mpa:100,source:"Illustrative allowable"}};
 const before=structuredClone(snapshot);
 const held=studyRowLocalReceipt({model:null,error:"Load outside candidate span",params:{L_mm:1000}},shape,snapshot,"R",[]);
 assert.deepEqual(held,{local:"NOT EVALUATED — candidate not built",localShort:"NOT EVALUATED — candidate not built",localReceipt:{}});
 assert.deepEqual(snapshot,before);
 const valid=studyRowLocalReceipt({model:{metadata:{parametric_recipes:[]}},error:null,params:{L_mm:2000}},shape,snapshot,"R",[]);
 assert.equal(valid.localReceipt.plate_strip.ur,0.3);
 assert.equal(valid.localReceipt.shape_dimension.status,"MEETS_ENTERED_LIMIT");
 assert.match(valid.localShort,/MEETS_ENTERED_LIMIT UR 0.3/);
 assert.deepEqual(studyRowLocalReceipt({model:null,params:{L_mm:1000}},shape,snapshot,"R",[]),held);
});
