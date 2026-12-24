// Public vendor reference values only; never interpret 2015 seismic as 2024 industrial code.
import {createEmptyWorkbench} from "../../web/workbench-store.mjs";
import {ENVIRONMENTAL_CONTRACT,ENVIRONMENTAL_REGISTRY_REVISION,ENVIRONMENTAL_PROFILES,recordEnvironmentalBasis,environmentalBasisState} from "../../web/environmental-code-profile.mjs";
import {planProjectWind,applyProjectWind} from "../../web/environmental-wind.mjs";
import {planMassRegister,planProjectSeismic,applyProjectSeismic} from "../../web/environmental-seismic.mjs";
import {CATALOG} from "./wind_ws02_fixtures.mjs";
import assert from "node:assert/strict";
const W="Bentley STAAD.Pro Help v2024, IS 875 Part 3:2015 validation example, https://docs.bentley.com/LiveContent/web/STAAD.Pro%20Help-v2024/en/topics/Verification/06%20Loading/v-stpst_IS875_P3_2015_Wind_Generation_on_Clad_Rect_Building.html";
const Q="Bentley STAAD.Pro Help v2026, legacy IS 1893 Part 4:2015 response spectrum example published minimum scalar only, https://docs.bentley.com/LiveContent/web/STAAD.Pro-v2026.0.0/Help/en/topics/Verification/06%20Loading/v-stpst_IS_1893_2015_Response_Spectrum.html";
const inactive=()=>({mode:"NOT_IN_SCOPE",value:null,unit:null,load_level:null,source_ref:null});
const input=(value,unit,level,source_ref)=>({mode:"APPROVED_INPUT",value,unit,load_level:level,source_ref});
function base(id){
 const m=createEmptyWorkbench("IS_REFERENCE_SURROGATE_"+id);m.metadata.include_self_weight=false;
 m.joint_ports=[0,3].map((y,i)=>({id:"N"+i,xyz_m:[0,y,0],connection_kind:"rigid",releases_6dof:[false,false,false,false,false,false],eccentric_offset_xyz_m:[0,0,0]}));
 m.members=[{id:"M0",ni_port:"N0",nj_port:"N1",xi_m:0,yi_m:0,zi_m:0,xj_m:0,yj_m:3,zj_m:0,section:"CHS 168.3x6.3",role:"column",physical_span_id:"REFERENCE_SURROGATE",rotation_deg:0,rotated_90:false,releases_i:[false,false,false,false,false,false],releases_j:[false,false,false,false,false,false],pinned:false,is_cantilever:true}];
 m.supports=[{id:"S0",port_id:"N0",xyz_m:[0,0,0],orientation:"floor_post",restraint_6dof:[true,true,true,true,true,true]}];
 m.load_combinations={ULS:{U0:{D:1}},SLS:{S0:{D:1}}};return m;
}
function review(m,wind,seismic,source,edition){
 return recordEnvironmentalBasis(m,{schema:ENVIRONMENTAL_CONTRACT,registry_revision:ENVIRONMENTAL_REGISTRY_REVISION,profile_id:"PROJECT_INPUT",edition,jurisdiction:"Reference-only; no actual project site",authority_ref:source,amendments:"No adopted code or revision compatibility qualification",structure_class:"SELF_FOUNDED_RACK",project_id:m.project_id,resistance_basis:m.code_basis,wind,seismic,review:{confirmed:true,note:"Automated reference-only test; no professional project approval"}},{confirmed:true});
}
function holds(model,plan){
 const basis=model.metadata.environmental_load_basis,held=[];
 for(const p of ENVIRONMENTAL_PROFILES.filter(p=>p.id!=="PROJECT_INPUT")){
  const edition=p.edition??(p.id==="IS_INDUSTRIAL_PROJECT"?"IS 1893 Part 4:2024 intent only":"Unresolved adopted edition");
  const m=recordEnvironmentalBasis(model,{...basis,profile_id:p.id,edition},{confirmed:true});
  assert.equal(environmentalBasisState(m).status,"HOLD_UNQUALIFIED_PROFILE");assert.throws(()=>plan(m),/HOLD|project-approved/i);held.push(p.id);
 }return held;
}
function wind(id,value,unit,azimuthDeg){
 const model=review(base(id),input(value,unit,"CHARACTERISTIC",W+"; separate published reference scalar pressure, no site selection"),inactive(),W,"IS 875 Part 3:2015 vendor reference only");
 const opt={batchId:"REF",memberIds:["M0"],sectionRows:CATALOG,azimuthDeg,forceCoefficient:1,exposureMultiplier:1,shieldingMultiplier:1,panelCount:4,sideOnlyConfirmed:true,reviewNote:"Synthetic unit drag and separate pressure witnesses; no code force coefficients, site or clad building geometry"};
 const held=holds(model,m=>planProjectWind(m,opt)),plan=planProjectWind(model,opt),next=applyProjectWind(model,plan,{confirmed:true});
 next.load_combinations={ULS:{U_REF:{ENVW_REF:1}},SLS:{S_REF:{ENVW_REF:1}}};return {id,model:next,plan,held};
}
function seismic(){
 const id="LEGACY_MINIMUM_SCALAR",model=review(base(id),inactive(),input(.0275,"g","STRENGTH",Q+"; externally declared example minimum scalar fraction, NOT a project factor"),Q,"IS 1893 Part 4:2015 historical witness only; not 2024");
 const mass=245.175*1000/model.analysis.gravity_m_s2;
 const register=planMassRegister(model,{steelIds:[],sectionRows:[],pointMasses:[{source_id:"ATT:LEGACY_TOTAL",category:"OTHER_ATTACHED",source_ref:Q+"; aggregate weight 245.175kN converted using declared gravity",target_type:"port",target_id:"N1",station_ratio:null,offset_xyz_m:[0,0,0],mass,unit:"kg"}],operatingState:"Scalar historical reference only",reviewNote:"Aggregate source weight already includes all example mass; artificial steel excluded",exclusionsReviewed:true});
 const opt={batchId:"REF",register,direction:"+Z",axisSource:"Signed artificial surrogate axis",panelCount:4,reviewNote:"Minimum base shear scalar transfer only, no response spectrum, modal analysis, distribution or current code",confirmedStatic:true};
 const held=holds(model,m=>planProjectSeismic(m,opt)),plan=planProjectSeismic(model,opt),next=applyProjectSeismic(model,plan,{confirmed:true});
 next.load_combinations.ULS={U_REF:{ENVS_REF:1}};return {id,model:next,plan,held};
}
// Separate source pressure magnitudes; opposite signs are synthetic axis witnesses,
// not concurrent cases or vendor-building direction/pressure coefficients.
if(process.argv[1]?.endsWith("ws10_is_reference_project_inputs.mjs"))console.log(JSON.stringify([wind("UNRESTRICTED_PRESSURE",1461.2535,"Pa",0),wind("REDUCED_PRESSURE",1.0652538015,"kPa",180),seismic()]));
