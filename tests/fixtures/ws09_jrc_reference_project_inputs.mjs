// Public JRC worked-example observations only; no code implementation or building recreation.
import {createEmptyWorkbench,createWorkbenchStore} from "../../web/workbench-store.mjs";
import {globalInterfaceLoad} from "../../web/workbench-attachment.mjs";
import {ENVIRONMENTAL_CONTRACT,ENVIRONMENTAL_REGISTRY_REVISION,ENVIRONMENTAL_PROFILES,recordEnvironmentalBasis,environmentalBasisState} from "../../web/environmental-code-profile.mjs";
import {planProjectWind,applyProjectWind} from "../../web/environmental-wind.mjs";
import {planMassRegister,planProjectSeismic,applyProjectSeismic} from "../../web/environmental-seismic.mjs";
import {CATALOG} from "./wind_ws02_fixtures.mjs";
import assert from "node:assert/strict";
const W="European Commission JRC96658 (2015) printed p28, https://op.europa.eu/en/publication-detail/-/publication/3e7dffba-3578-49bf-80e9-b6f1688653a1/";
const Q="European Commission JRC68411 (2012) §5.7 printed pp113–114, https://op.europa.eu/en/publication-detail/-/publication/0832e2c3-ad31-42e6-a365-972dfbe66998/language-en";
const inactive=()=>({mode:"NOT_IN_SCOPE",value:null,unit:null,load_level:null,source_ref:null});
const input=(value,unit,level,source_ref)=>({mode:"APPROVED_INPUT",value,unit,load_level:level,source_ref});
function base(id,heights=[0,3],section="CHS 168.3x6.3"){
 const m=createEmptyWorkbench("JRC_REFERENCE_SURROGATE_"+id);m.metadata.include_self_weight=false;
 m.joint_ports=heights.map((y,i)=>({id:"N"+i,xyz_m:[0,y,0],connection_kind:"rigid",releases_6dof:[false,false,false,false,false,false],eccentric_offset_xyz_m:[0,0,0]}));
 m.members=heights.slice(1).map((y,i)=>({id:"M"+i,ni_port:"N"+i,nj_port:"N"+(i+1),xi_m:0,yi_m:heights[i],zi_m:0,xj_m:0,yj_m:y,zj_m:0,section,role:"column",physical_span_id:"REFERENCE_SURROGATE",rotation_deg:0,rotated_90:false,releases_i:[false,false,false,false,false,false],releases_j:[false,false,false,false,false,false],pinned:false,is_cantilever:true}));
 m.supports=[{id:"S0",port_id:"N0",xyz_m:[0,0,0],orientation:"floor_post",restraint_6dof:[true,true,true,true,true,true]}];
 m.load_combinations={ULS:{U0:{D:1}},SLS:{S0:{D:1}}};return m;
}
function review(model,wind,seismic,source){
 const rec={schema:ENVIRONMENTAL_CONTRACT,registry_revision:ENVIRONMENTAL_REGISTRY_REVISION,profile_id:"PROJECT_INPUT",edition:"JRC first-generation reference example only",jurisdiction:"Reference-only; no project site",authority_ref:source,amendments:"No adopted EN or National Annex qualification",structure_class:"SELF_FOUNDED_RACK",project_id:model.project_id,resistance_basis:model.code_basis,wind,seismic,review:{confirmed:true,note:"Automated source reference test, not professional project approval"}};
 return recordEnvironmentalBasis(model,rec,{confirmed:true});
}
function verifyHeld(model,apply){
 const origin=model.metadata.environmental_load_basis,held=[];
 for(const p of ENVIRONMENTAL_PROFILES.filter(p=>p.id!=="PROJECT_INPUT")){
  const m=recordEnvironmentalBasis(model,{...origin,profile_id:p.id,edition:p.edition??"Unresolved adopted edition"},{confirmed:true});
  assert.equal(environmentalBasisState(m).status,"HOLD_UNQUALIFIED_PROFILE");assert.throws(()=>apply(m),/HOLD|project-approved/i);held.push(p.id);
 }return held;
}
export function windWitness(id,value,unit){
 const model=review(base(id),input(value,unit,"CHARACTERISTIC",W+"; peak velocity pressure externally declared; synthetic projected area only"),inactive(),W);
 const opt={batchId:"REF",memberIds:["M0"],sectionRows:CATALOG,azimuthDeg:0,forceCoefficient:1,exposureMultiplier:1,shieldingMultiplier:1,panelCount:4,sideOnlyConfirmed:true,reviewNote:"Unit coefficient purely synthetic for generic pressure-to-force transfer, not a code drag factor"};
 const held=verifyHeld(model,m=>planProjectWind(m,opt));
 const plan=planProjectWind(model,opt),next=applyProjectWind(model,plan,{confirmed:true});
 next.load_combinations={ULS:{U_REF:{ENVW_REF:1}},SLS:{S_REF:{ENVW_REF:1}}};
 return {id,model:next,plan,held};
}
export function seismicWitness(){
 const id="TOTAL_BASE_SHEAR",model=review(base(id),inactive(),input(.884,"m/s²","STRENGTH",Q+"; declared reference effective scalar acceleration"),Q);
 const register=planMassRegister(model,{steelIds:[],sectionRows:[],pointMasses:[{source_id:"ATT:JRC_AGGREGATE",category:"OTHER_ATTACHED",source_ref:Q+"; rounded aggregate mass 3060 t",target_type:"port",target_id:"N1",station_ratio:null,offset_xyz_m:[0,0,0],mass:3060,unit:"t"}],operatingState:"Scalar reference only",reviewNote:"Aggregate includes steel; artificial column mass excluded, not a physical mass distribution",exclusionsReviewed:true});
 const opt={batchId:"REF",register,direction:"+Z",axisSource:"Explicit signed surrogate axis",panelCount:4,reviewNote:"Generic scalar mass transfer only; not a code ELF method",confirmedStatic:true};
 const held=verifyHeld(model,m=>planProjectSeismic(m,opt)),plan=planProjectSeismic(model,opt),next=applyProjectSeismic(model,plan,{confirmed:true});
 next.load_combinations.ULS={U_REF:{ENVS_REF:1}};return {id,model:next,plan,held};
}
export function storeyWitness(){
 // Different source scope: frame-specific precomputed loads, not the whole-building mass above.
 // Enter six forces through generic point-action authoring, not wind/seismic or external supported-system import.
 const id="ONE_FRAME_EXPLICIT_STOREYS",forces=[27.9,55.8,83.7,111.6,139.5,167.5],heights=[0,2.9,5.8,8.7,11.6,14.5,17.4];
 const model=base(id,heights,"UC 305x305x118");model.metadata.reference_only={source_ref:Q,scope:"Generic explicit point loads, artificial one-column surrogate; no code or actual frame qualification"};
 const store=createWorkbenchStore(model),next=structuredClone(model);
 next.interface_loads=forces.map((force,i)=>{const p=model.joint_ports[i+1];return globalInterfaceLoad(model,{id:"REF_"+(i+1),label:"Source reference storey "+(i+1),target_type:"port",target_id:p.id,xyz_m:p.xyz_m,station_ratio:null,interface_kind:"anchor",actions_by_case:{JRC_REF:{FX:force,FY:0,FZ:0,MX:0,MY:0,MZ:0}}},p.xyz_m.map(x=>x*1000));});
 next.load_combinations={ULS:{U_REF:{JRC_REF:1}},SLS:{S0:{D:1}}};
 store.applyCanonicalEdit(next,"reference_generic_point_actions");
 return {id,model:store.getModel(),plan:null,held:[]};
}
if(process.argv[1]?.endsWith("ws09_jrc_reference_project_inputs.mjs"))console.log(JSON.stringify([windWitness("P33",1.7445628125,"kPa"),windWitness("P21",1629.1546875,"Pa"),seismicWitness(),storeyWitness()]));
