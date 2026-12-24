// Source-linked *scalar* project-input witness, not a FEMA rack model or code method.
// Independent reference values and precision are checked separately in Python.
import {createEmptyWorkbench} from "../../web/workbench-store.mjs";
import {ENVIRONMENTAL_CONTRACT,ENVIRONMENTAL_REGISTRY_REVISION,recordEnvironmentalBasis,environmentalBasisState,ENVIRONMENTAL_PROFILES} from "../../web/environmental-code-profile.mjs";
import {planMassRegister,planProjectSeismic,applyProjectSeismic} from "../../web/environmental-seismic.mjs";
import assert from "node:assert/strict";
const source="FEMA P-1051 (2016), Section 17.2, https://www.wbdg.org/FFC/DHS/fema_p_1051_design_examples_2015.pdf#page=882";
const observations=[
 {id:"TRANSVERSE",weight_kip:36,accel_g:0.17142857142857143,direction:"+X",locator:"17.2.3, printed pp. 17-9"},
 {id:"LONGITUDINAL",weight_kip:432,accel_g:0.18461538461538462,direction:"+Z",locator:"17.2.4, printed pp. 17-11–12"},
];
export function sourceWitness(row){
 const base=createEmptyWorkbench("REFERENCE_SCALAR_"+row.id);base.metadata.include_self_weight=false;
 base.joint_ports=[0,3].map((y,i)=>({id:"N"+i,xyz_m:[0,y,0],connection_kind:"rigid",releases_6dof:[false,false,false,false,false,false],eccentric_offset_xyz_m:[0,0,0]}));
 base.members=[{id:"M0",ni_port:"N0",nj_port:"N1",xi_m:0,yi_m:0,zi_m:0,xj_m:0,yj_m:3,zj_m:0,section:"CHS 168.3x6.3",role:"column",physical_span_id:"REFERENCE_SCALAR_ONLY",rotation_deg:0,rotated_90:false,releases_i:[false,false,false,false,false,false],releases_j:[false,false,false,false,false,false],pinned:false,is_cantilever:true}];
 base.supports=[{id:"S0",port_id:"N0",xyz_m:[0,0,0],orientation:"floor_post",restraint_6dof:[true,true,true,true,true,true]}];
 base.load_combinations={ULS:{U0:{D:1}},SLS:{S0:{D:1}}};
 const basis={schema:ENVIRONMENTAL_CONTRACT,registry_revision:ENVIRONMENTAL_REGISTRY_REVISION,profile_id:"PROJECT_INPUT",edition:"FEMA P-1051 (2016) reference arithmetic only",jurisdiction:"Reference witness only; not a project location",authority_ref:source+" "+row.locator,amendments:"No adopted code qualification",structure_class:"SELF_FOUNDED_RACK",project_id:base.project_id,resistance_basis:base.code_basis,wind:{mode:"NOT_IN_SCOPE",value:null,unit:null,load_level:null,source_ref:null},seismic:{mode:"APPROVED_INPUT",value:row.accel_g,unit:"g",load_level:"STRENGTH",source_ref:source+" "+row.locator+"; separately declared reference acceleration, not code calculation"},review:{confirmed:true,note:"Automated reference-only test consent; not an engineer review or project approval"}};
 const model=recordEnvironmentalBasis(base,basis,{confirmed:true});
 const mass=row.weight_kip*4.4482216152605*1000/model.analysis.gravity_m_s2;
 const register=planMassRegister(model,{steelIds:[],sectionRows:[],pointMasses:[{source_id:"ATT:REFERENCE_TOTAL_"+row.id,category:"OTHER_ATTACHED",source_ref:source+" "+row.locator+"; aggregate reference weight converted to kg using declared model gravity",target_type:"port",target_id:"N1",station_ratio:null,offset_xyz_m:[0,0,0],mass,unit:"kg"}],operatingState:"Scalar reference only",reviewNote:"The reference total weight already includes steel; surrogate member mass is excluded. Not physical rack weight distribution.",exclusionsReviewed:true});
 const args={batchId:"REF",register,direction:row.direction,axisSource:"Explicit signed surrogate axis, independent reference magnitude only",panelCount:4,reviewNote:"Scalar inertia check only; no ELF distribution, drift, stability or material-code compliance",confirmedStatic:true};
 // An explicit published example reference never unlocks any code-intent profile.
 const holds=[];
 for(const p of ENVIRONMENTAL_PROFILES.filter(p=>p.id!=="PROJECT_INPUT")){
  const intent=recordEnvironmentalBasis(base,{...basis,profile_id:p.id,edition:p.edition??"Explicit unresolved adopted edition",seismic:{mode:"CODE_REQUESTED",value:null,unit:null,load_level:null,source_ref:source}},{confirmed:true});
  assert.equal(environmentalBasisState(intent).status,"HOLD_UNQUALIFIED_PROFILE");
  assert.throws(()=>planProjectSeismic(intent,args),/HOLD/);
  const withInput=recordEnvironmentalBasis(base,{...basis,profile_id:p.id,edition:p.edition??"Explicit unresolved adopted edition"},{confirmed:true});
  assert.equal(environmentalBasisState(withInput).status,"HOLD_UNQUALIFIED_PROFILE");
  assert.throws(()=>planProjectSeismic(withInput,args),/HOLD/);holds.push(p.id);
 }
 const plan=planProjectSeismic(model,args),next=applyProjectSeismic(model,plan,{confirmed:true});
 next.load_combinations.ULS={U_REF:{ENVS_REF:1}};
 return {id:row.id,model:next,plan,holds};
}
if(process.argv[1]?.endsWith("ws08_fema_reference_project_inputs.mjs"))console.log(JSON.stringify(observations.map(sourceWitness)));
