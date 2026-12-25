import test from "node:test";
import assert from "node:assert/strict";
import {projectWindMember,uniformLineActionStations,planProjectWind,applyProjectWind,environmentalWindIssues,removeProjectWind,WIND_RECEIPT_KEY} from "../web/environmental-wind.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
import {basisFixture,CATALOG} from "./fixtures/wind_ws02_fixtures.mjs";
const near=(a,b,eps=1e-10)=>assert.ok(Math.abs(a-b)<eps,`${a} versus ${b}`);
const member=(a,b,rotation_deg=0,rotated_90=false,section="CHS TEST")=>({id:"M1",ni_port:"N1",nj_port:"N2",role:"column",physical_span_id:"M1",section,xi_m:a[0],yi_m:a[1],zi_m:a[2],xj_m:b[0],yj_m:b[1],zj_m:b[2],rotation_deg,rotated_90});
const chs={name:"CHS TEST",D:.2,B:.2,section_type:"CHS",source:"Synthetic circular dimensions"},rhs={name:"RHS TEST",D:.4,B:.2,section_type:"RHS",source:"Synthetic rectangle dimensions"};
test("wind side projection handles arbitrary azimuth, longitudinal projection, rectangle rotation and explicit rolled envelope",()=>{
 near(projectWindMember(member([0,0,0],[0,6,0]),chs,[1,0,0]).projected_area_m2,1.2);
 near(projectWindMember(member([0,0,0],[6,0,0]),chs,[1,0,0]).projected_area_m2,0);
 near(projectWindMember(member([0,0,0],[6,0,0]),chs,[Math.SQRT1_2,0,Math.SQRT1_2]).projected_area_m2,1.2*Math.SQRT1_2);
 for(const [rotation,swap,w] of [[0,false,.2],[90,false,.4],[0,true,.4]])near(projectWindMember(member([0,0,0],[0,6,0],rotation,swap,rhs.name),rhs,[1,0,0]).projected_area_m2,6*w);
 assert.throws(()=>projectWindMember(member([0,0,0],[0,6,0],0,false,rhs.name),{...rhs,section_type:"UB"},[1,0,0]));
 assert.equal(projectWindMember(member([0,0,0],[0,6,0],0,false,rhs.name),{...rhs,section_type:"UB"},[1,0,0],{openEnvelopeReviewed:true}).method,"REVIEWED_BOUNDING_ENVELOPE_SIDE");
 assert.throws(()=>projectWindMember(member([0,0,0],[0,6,0],0,false,rhs.name),{...rhs,section_type:"PFC"},[1,0,0],{openEnvelopeReviewed:true}));
});
test("two-point composite quadrature exactly integrates constant through cubic influence functions",()=>{
 for(const n of [1,2,4,8]){const r=uniformLineActionStations(n);
  for(let j=0;j<=3;j++)near(r.reduce((s,x)=>s+x.weight*x.station_ratio**j,0),1/(j+1));}
 for(const n of ["4",0,9,1.5])assert.throws(()=>uniformLineActionStations(n));
});
test("signed resultants, split invariant, no hidden combination or model defaults",()=>{
 const a=basisFixture(),b=basisFixture(true),c=basisFixture(false,180);
 assert.deepEqual(a.base.load_combinations,{ULS:{U0:{D:1}},SLS:{S0:{D:1}}});assert.equal(a.base.interface_loads.length,0);
 near(a.plan.total_force_kN[0],1.25*1.2*.1683*3);near(a.plan.total_moment_origin_kNm[2],-1.5*a.plan.total_force_kN[0]);
 near(a.plan.total_force_kN[0],b.plan.total_force_kN[0]);near(a.plan.total_moment_origin_kNm[2],b.plan.total_moment_origin_kNm[2]);
 near(c.plan.total_force_kN[0],-a.plan.total_force_kN[0]);assert.deepEqual(environmentalWindIssues(a.model,{requireCombinations:true}),[]);
 assert.ok(a.plan.generated_rows.every(l=>l.interface_kind==="environmental"&&Object.keys(l.actions_by_case.ENVW_TEST).length===6));
});
test("receipt custody blocks copied, edited, stale geometry, duplicate and omitted cases",()=>{
 const {model}=basisFixture(),store=createWorkbenchStore(model);
 for(const change of [
 m=>m.interface_loads[0].actions_by_case.ENVW_TEST.FX=22,
 m=>m.interface_loads.push({...structuredClone(m.interface_loads[0]),id:"ENVW_COPY"}),
 m=>m.members[0].rotation_deg=11,
 m=>m.metadata.environmental_load_basis.wind.value=8,
 m=>delete m.metadata[WIND_RECEIPT_KEY]
 ]){const bad=structuredClone(model);change(bad);assert.ok(environmentalWindIssues(bad).length);assert.throws(()=>store.applyCanonicalEdit(bad,"json_edit"),/wind/i);}
 assert.throws(()=>store.updateMember("M0",{rotation_deg:90}),/wind/i);
 assert.ok(environmentalWindIssues({...model,load_combinations:null},{requireCombinations:true}).length);
 assert.throws(()=>removeProjectWind(model,"TEST",{confirmed:true,reason:"test"}),/combination/);
 const empty={...model,load_combinations:{ULS:{U0:{D:1}},SLS:{S0:{D:1}}}};
 const removed=removeProjectWind(empty,"TEST",{confirmed:true,reason:"test removal"});assert.equal(removed.interface_loads.length,0);assert.equal(removed.metadata.environmental_wind_removals[0].retired_receipt.batch_id,"TEST");
 assert.throws(()=>planProjectWind(removed,{batchId:"TEST",memberIds:["M0"],sectionRows:CATALOG,azimuthDeg:0,forceCoefficient:1,exposureMultiplier:1,shieldingMultiplier:1,panelCount:1,sideOnlyConfirmed:true,reviewNote:"test"}),/Duplicate/);
});
test("preview requires exact explicit pressure inputs and cannot apply stale model",()=>{
 const {model,plan}=basisFixture();const clean=removeProjectWind({...model,load_combinations:{ULS:{U0:{D:1}},SLS:{S0:{D:1}}}},"TEST",{confirmed:true,reason:"synthetic"});
 const args={batchId:"OTHER",memberIds:["M0"],sectionRows:CATALOG,azimuthDeg:0,forceCoefficient:1,exposureMultiplier:1,shieldingMultiplier:1,panelCount:2,sideOnlyConfirmed:true,reviewNote:"test"};
 assert.throws(()=>planProjectWind(clean,{...args,forceCoefficient:"1"}));assert.throws(()=>planProjectWind(clean,{...args,sideOnlyConfirmed:false}));
 const preview=planProjectWind(clean,args);assert.throws(()=>applyProjectWind(clean,preview),/review/);
 const stale=structuredClone(clean);stale.members[0].yj_m=4;assert.throws(()=>applyProjectWind(stale,preview,{confirmed:true}),/changed/);
 assert.equal(clean.interface_loads.length,0);assert.equal(plan.analysis_scope,"PROJECT_INPUT_COMPOSITE_GAUSS_POINT_REPRESENTATION");
});
test("explicit pressure-zone override changes only its selected member and conserves signed resultant",()=>{
 const {base}=basisFixture(true);const args={batchId:"ZONE",memberIds:["M0","M1"],sectionRows:CATALOG,azimuthDeg:0,forceCoefficient:1.2,exposureMultiplier:1,shieldingMultiplier:1,panelCount:2,sideOnlyConfirmed:true,reviewNote:"synthetic zones",memberExposureOverrides:{M1:{multiplier:2,source_ref:"Synthetic approved upper zone"}}};
 const p=planProjectWind(base,args);const low=1.25*1.2*.1683*1.5;
 near(p.members[0].total_force_kN[0],low);near(p.members[1].total_force_kN[0],2*low);
 near(p.total_force_kN[0],3*low);near(p.total_moment_origin_kNm[2],-low*.75-2*low*2.25);
 assert.equal(p.members[1].exposure_source,"Synthetic approved upper zone");
 assert.throws(()=>planProjectWind(base,{...args,memberExposureOverrides:{M99:{multiplier:2,source_ref:"unknown"}}}));
 assert.throws(()=>planProjectWind(base,{...args,memberExposureOverrides:{M1:{multiplier:"2",source_ref:"bad type"}}}));
});
