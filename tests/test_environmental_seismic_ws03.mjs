import test from "node:test";
import assert from "node:assert/strict";
import {seismicFixture,POINT} from "./fixtures/seismic_ws03_fixtures.mjs";
import {planMassRegister,planProjectSeismic,environmentalSeismicIssues,applyProjectSeismic,removeProjectSeismic} from "../web/environmental-seismic.mjs";
import {CATALOG} from "./fixtures/wind_ws02_fixtures.mjs";
const near=(a,b)=>assert.ok(Math.abs(a-b)<1e-10, a+" != "+b);
const args=(r,direction="-Z")=>({batchId:"Q2",register:r,direction,axisSource:"Signed approved synthetic witness",panelCount:4,reviewNote:"Reviewed equivalent static",confirmedStatic:true});
test("WS03 source-bound steel mass, split invariance and all signed axes",()=>{
 const c=seismicFixture(),split=seismicFixture({split:true}),m=CATALOG.find(s=>s.name==="CHS 168.3x6.3").mass_kg_m*3;
 near(c.register.total_mass_kg,m);near(c.plan.total_force_kN[0],m*.2*9.81/1000);near(c.plan.total_moment_origin_kNm[2],-m*.2*9.81*1.5/1000);
 near(c.plan.total_force_kN[0],split.plan.total_force_kN[0]);near(c.plan.total_moment_origin_kNm[2],split.plan.total_moment_origin_kNm[2]);
 for(const [direction,k,sign] of [["-X",0,-1],["+Y",1,1],["-Y",1,-1],["+Z",2,1],["-Z",2,-1]]){
  const a=seismicFixture({direction});near(a.plan.total_force_kN[k],sign*m*.2*9.81/1000);
  assert.deepEqual(environmentalSeismicIssues(a.model,{requireCombinations:true}),[]);
 }
});
test("WS03 point masses preserve original units, station, signed eccentric moment once",()=>{
 const q=seismicFixture({steel:false,points:[POINT]});
 near(q.register.total_mass_kg,200);near(q.plan.total_force_kN[0],.3924);near(q.plan.total_moment_origin_kNm[1],.25*.3924);near(q.plan.total_moment_origin_kNm[2],-1.5*.3924);
 const l=q.plan.generated_rows[0];assert.equal(l.station_ratio,.5);assert.equal(l.action_reference,"target");assert.deepEqual(l.eccentricity_xyz_m,[0,0,0]);near(l.actions_by_case.ENVS_Q.MY,.0981);
 const port=seismicFixture({steel:false,points:[{...POINT,target_type:"port",target_id:"N1",station_ratio:null}]});near(port.plan.total_moment_origin_kNm[2],-3*.3924);
});
test("WS03 stale, duplicate, tampered sources and mass states refuse",()=>{
 const c=seismicFixture(),p=seismicFixture({steel:false,points:[POINT]});
 for(const mutate of [m=>m.metadata.environmental_load_basis.seismic.value=.3,m=>m.analysis.gravity_m_s2=10,m=>m.members[0].yj_m=4,m=>m.interface_loads[0].actions_by_case.ENVS_Q.FX=99,m=>m.interface_loads.push(structuredClone(m.interface_loads[0])),m=>m.metadata.environmental_seismic_receipts[0].mass_register.total_mass_kg=1]){
  const m=structuredClone(c.model);mutate(m);assert.ok(environmentalSeismicIssues(m).length);
 }
 assert.throws(()=>planMassRegister(p.base,{steelIds:[],sectionRows:CATALOG,pointMasses:[POINT,POINT],operatingState:"Operating",reviewNote:"Review",exclusionsReviewed:true}),/Distinct/);
 assert.throws(()=>planProjectSeismic(c.model,args(p.register)),/same exact mass register/);
 assert.throws(()=>planProjectSeismic(c.model,args(c.register,"+X")),/Duplicate signed/);
 assert.throws(()=>planProjectSeismic(c.base,{...args(c.register),axisSource:""}),/authority/);
});
test("WS03 explicit combinations, directions, transfer and no double factoring",()=>{
 const c=seismicFixture(),plan=planProjectSeismic(c.model,args(c.register)),m=applyProjectSeismic(c.model,plan,{confirmed:true});
 assert.ok(environmentalSeismicIssues(m,{requireCombinations:true}).length);
 m.load_combinations.ULS.U2={ENVS_Q2:1};m.load_combinations.SLS.S2={ENVS_Q2:1};assert.deepEqual(environmentalSeismicIssues(m,{requireCombinations:true}),[]);
 m.load_combinations.ULS.U2.ENVS_Q=1;assert.ok(environmentalSeismicIssues(m,{requireCombinations:true}).length);
 delete m.load_combinations.ULS.U2.ENVS_Q;m.load_combinations.ULS.U2.ENVW_W=1;assert.ok(environmentalSeismicIssues(m,{requireCombinations:true}).length);
 for(const level of ["SERVICE","STRENGTH"]){const q=seismicFixture({level});assert.deepEqual(environmentalSeismicIssues(q.model,{requireCombinations:true}),[]);if(level==="SERVICE")q.model.load_combinations.ULS.U_Q={ENVS_Q:1};else q.model.load_combinations.ULS.U_Q.ENVS_Q=1.3;assert.ok(environmentalSeismicIssues(q.model,{requireCombinations:true}).length);}
});
test("WS03 pure preview/apply, reversible removal with archived source, no reuse",()=>{
 const c=seismicFixture(),snapshot=structuredClone(c.base);applyProjectSeismic(c.base,c.plan,{confirmed:true});assert.deepEqual(c.base,snapshot);
 assert.throws(()=>removeProjectSeismic(c.model,"Q",{confirmed:true,reason:"reviewed"}),/combination/);
 const m=structuredClone(c.model);m.load_combinations=c.base.load_combinations;
 const next=removeProjectSeismic(m,"Q",{confirmed:true,reason:"new mass register"});assert.equal(next.interface_loads.length,0);assert.equal(next.metadata.environmental_seismic_removals[0].retired_receipt.mass_register.total_mass_kg,c.register.total_mass_kg);
 assert.throws(()=>planProjectSeismic(next,{...args(c.register),batchId:"Q"}),/reused/);
});
test("WS03 coexistence with distinct reviewed wind batch, not joint combined",async()=>{
 const {recordEnvironmentalBasis}=await import("../web/environmental-code-profile.mjs");
 const {planProjectWind,applyProjectWind,environmentalWindIssues}=await import("../web/environmental-wind.mjs");
 const s=seismicFixture(),b=s.base.metadata.environmental_load_basis;
 const base=recordEnvironmentalBasis(s.base,{...b,wind:{mode:"APPROVED_INPUT",value:1.25,unit:"kPa",load_level:"CHARACTERISTIC",source_ref:"Synthetic wind pressure"}},{confirmed:true});
 const wp=planProjectWind(base,{batchId:"W",memberIds:["M0"],sectionRows:CATALOG,azimuthDeg:0,forceCoefficient:1.2,exposureMultiplier:1,shieldingMultiplier:1,panelCount:4,sideOnlyConfirmed:true,reviewNote:"Reviewed side wind"});
 const wind=applyProjectWind(base,wp,{confirmed:true}),qp=planProjectSeismic(wind,{...args(s.register,"+X"),batchId:"Q"});
 const both=applyProjectSeismic(wind,qp,{confirmed:true});both.load_combinations={ULS:{UW:{ENVW_W:1},UQ:{ENVS_Q:1}},SLS:{SW:{ENVW_W:1},SQ:{ENVS_Q:1}}};
 assert.deepEqual(environmentalWindIssues(both,{requireCombinations:true}),[]);assert.deepEqual(environmentalSeismicIssues(both,{requireCombinations:true}),[]);
 both.load_combinations.ULS.UQ.ENVW_W=1;assert.ok(environmentalSeismicIssues(both,{requireCombinations:true}).length);
});
